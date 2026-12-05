// SPDX-License-Identifier: MIT
// Actual FM-1 virtual CPU/USB paired with the pinned CYDaux C++ foreground codec.
// No physical bridge, radio, flash or publication of target binaries.
use fm1_soc::machine::{Machine, Options};
use fm1_soc::periph::{Action,key_id};
use std::{fs,io::{Write,BufRead,BufReader},path::Path,process::{Child,ChildStdin,ChildStdout,Command,Stdio}};
mod interactive;
struct Relay { child:Child, input:ChildStdin, output:BufReader<ChildStdout> }
impl Relay {
    fn new()->Self {
        let mut child=Command::new("python3").arg(std::env::var("CYDAUX_TCP_RELAY").unwrap())
            .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().expect("TCP relay");
        let input=child.stdin.take().unwrap();let output=BufReader::new(child.stdout.take().unwrap());
        Self{child,input,output}
    }
    fn cmd(&mut self,s:&str)->String {
        writeln!(self.input,"{s}").unwrap();self.input.flush().unwrap();
        let mut line=String::new();assert!(self.output.read_line(&mut line).unwrap()>0,"relay closed");
        line.trim_end().to_string()
    }
    fn control(&mut self,op:&str,ms:u32,expected:&str){assert_eq!(self.cmd(&format!("{op} {ms}")),expected);}
    fn bytes(&mut self,op:&str,ms:u32,b:&[u8],expected:&str)->Vec<u8>{
        let hex:String=b.iter().map(|v|format!("{v:02x}")).collect();
        let actual=self.cmd(&format!("{op} {ms} {hex}"));
        if expected=="STALE"{assert_eq!(actual,expected);return Vec::new();}
        assert_eq!(actual,format!("{expected} {hex}"));
        let wire=actual.split_once(' ').unwrap().1;
        (0..wire.len()).step_by(2).map(|i|u8::from_str_radix(&wire[i..i+2],16).unwrap()).collect()
    }
    fn finish(&mut self){assert_eq!(self.cmd("QUIT"),"QUIT");assert!(self.child.wait().unwrap().success());}
}
impl Drop for Relay {fn drop(&mut self){let _=self.child.kill();let _=self.child.wait();}}
extern "C" {
    fn pair_touch_open(generation:u32,session:u32,now:u32)->i32;
    fn pair_touch_close();
    fn pair_touch(phase:u32,x:i32,y:i32,generation:u32,now:u32)->i32;
    fn pair_begin(f:u32,s:u32,p:u32,intent:u32,now:u32)->i32;
    fn pair_pump(now:u32,out:*mut u8,capacity:usize)->i32;
    fn pair_receive(generation:u32,p:*const u8,n:usize,now:u32)->i32;
    fn pair_flags()->u32;
    fn pair_ticket()->u32;
    fn pair_outcome()->u32;
}
fn now(m:&Machine)->u32 {m.soc.periph.ms() as u32}
fn advance(m:&mut Machine,ms:u64) {
    let deadline=m.soc.periph.ms()+ms;
    for _ in 0..2_000_000 {
        if m.soc.periph.ms()>=deadline{return;}
        m.run(8192).expect("actual CPU/SoC execution");
    }
    panic!("clock stopped");
}
fn press(m:&mut Machine,name:&str) {
    let id=key_id(name).expect("reviewed panel key");
    m.soc.periph.apply(&Action::Key{id,down:true});advance(m,80);
    m.soc.periph.apply(&Action::Key{id,down:false});advance(m,80);
}
fn flags()->u32 {unsafe{pair_flags()}}
fn pump_checked(m:&mut Machine,relay:&mut Relay,generation:u32,busy:&mut usize,prior:&mut Option<Vec<u8>>)->Result<Option<Vec<u8>>, &'static str> {
    let mut request=[0u8;63];
    let n=unsafe{pair_pump(now(m),request.as_mut_ptr(),request.len())};
    if n<0 {return Err("companion retired");}
    if n==0{return Ok(None);}
    let b=&request[..n as usize];
    if let Some(old)=prior.take(){assert_eq!(b[6],5);assert_eq!(&b[14..b.len()-1],&old[..]);}
    assert!(m.soc.usb.midi_take().is_empty(),"unsolicited response");
    let forwarded=relay.bytes("SEND",now(m),b,"TX");
    println!("TX ms={} bytes={b:02x?}",now(m));m.soc.usb.midi_send(&forwarded);
    let deadline=m.soc.periph.ms()+500;
    for _ in 0..2_000_000 {
        if m.soc.periph.ms()>=deadline{break;}
        m.run(8192).expect("actual CPU while processing request");
        let mut replies=m.soc.usb.midi_take();if replies.is_empty(){continue;}
        assert_eq!(replies.len(),1);let r=replies.remove(0);
        println!("RX ms={} bytes={r:02x?}",now(m));
        let r=relay.bytes("REPLY",now(m),&r,"RX");
        assert_eq!(&r[7..13],&b[7..13]);
        assert_eq!(unsafe{pair_receive(generation,r.as_ptr(),r.len(),now(m))},1);
        if flags()&1==0 {return Err("correlated session retirement");}
        if r[6]==13&&r[19]==1{*busy+=1;*prior=Some(b[14..b.len()-1].to_vec());}
        if (r[6]==13||r[6]==15)&&r[19]==2{assert_eq!(unsafe{pair_ticket()},0,"QUEUED is not applied");}
        return Ok(Some(r));
    }
    panic!("no actual USB reply");
}
// The original qualification path remains fail-fast; only the interactive owner
// consumer handles explicit link retirement as a recoverable command outcome.
fn pump(m:&mut Machine,relay:&mut Relay,generation:u32,busy:&mut usize,prior:&mut Option<Vec<u8>>)->Option<Vec<u8>> {
    pump_checked(m,relay,generation,busy,prior).expect("companion unexpectedly retired")
}
fn pcm(m:&mut Machine,ms:u64,sounding:bool,path:&Path) {
    let start=m.soc.periph.audio.len();advance(m,ms);
    let p=&m.soc.periph.audio[start..];assert!(!p.is_empty());
    let nonzero=p.iter().filter(|s|**s!=0).count();assert_eq!(nonzero>0,sounding);
    let mut f=fs::File::create(path).unwrap();for &sample in p{f.write_all(&sample.to_le_bytes()).unwrap();}
    println!("PCM file={} values={} nonzero={nonzero}",path.display(),p.len());
}
fn transact_checked(m:&mut Machine,relay:&mut Relay,g:u32,x:i32,ticket:u32,busy:&mut usize)->Result<Vec<u8>, &'static str>{
    assert_eq!(unsafe{pair_touch(0,x,220,g,now(m))},0);
    assert_eq!(unsafe{pair_touch(2,x,220,g,now(m))},1);
    assert_eq!(unsafe{pair_touch(0,x,220,g,now(m))},0);
    assert_eq!(unsafe{pair_touch(2,x,220,g,now(m))},0); // no queued gesture while busy
    assert_eq!(unsafe{pair_ticket()},0);let mut prior=None;let mut ack=None;
    for _ in 0..40 {
        if let Some(r)=pump_checked(m,relay,g,busy,&mut prior)?{
            if r[6]==17{ack=Some(r);break;}
            if unsafe{pair_ticket()}!=0 {
                assert_eq!(unsafe{pair_ticket()},ticket);assert_eq!(flags()&8,0);
                assert!([3,4].contains(&unsafe{pair_outcome()}));
                assert_eq!(unsafe{pair_begin(1,1,1,0,now(m))},0);
            }
        }
        advance(m,20);
    }
    assert!(prior.is_none());assert_eq!(flags(),15);assert_eq!(unsafe{pair_ticket()},ticket);
    Ok(ack.expect("terminal ACK"))
}
fn transact(m:&mut Machine,relay:&mut Relay,g:u32,x:i32,ticket:u32,busy:&mut usize)->Vec<u8>{
    transact_checked(m,relay,g,x,ticket,busy).expect("companion unexpectedly retired")
}
fn main(){
    let args:Vec<String>=std::env::args().collect();
    assert!(args.len()==3 || (args.len()==4 && matches!(args[3].as_str(),"--interactive"|"--retirement-smoke")));
    let out=Path::new(&args[2]);
    let opts=Options{strict:false,jit:true,lcd_timed:true,..Options::default()};
    let mut m=Machine::from_image(fs::read(&args[1]).unwrap(),0x02000120,&opts);
    m.soc.usb_plug();m.soc.usb.audio_record(44100);advance(&mut m,1200);
    assert!(m.soc.usb.product().is_some());
    if args.len()==4 { interactive::run(&mut m,out,args[3]=="--retirement-smoke"); return; }
    press(&mut m,"PLAY");
    pcm(&mut m,100,true,&out.join("lead-in.s16le"));
    let mut busy=0;let mut prior=None;
    let mut relay=Relay::new();relay.control("OPEN",now(&m),"OPEN");
    assert_eq!(unsafe{pair_touch_open(1,81,now(&m))},1);
    assert!(pump(&mut m,&mut relay,1,&mut busy,&mut prior).is_some());assert_eq!(flags(),7);
    // Crossed/cancelled touches must never enqueue a wire mutation.
    for (phase,x) in [(0,80),(1,200),(2,80),(0,200),(3,200),(2,200)] {
        assert_eq!(unsafe{pair_touch(phase,x,220,1,now(&m))},0);
    }
    assert_eq!(flags(),7);assert_eq!(unsafe{pair_ticket()},0);
    let ack=transact(&mut m,&mut relay,1,200,1,&mut busy);
    pcm(&mut m,100,true,&out.join("rain.s16le"));
    let _=transact(&mut m,&mut relay,1,80,2,&mut busy);
    pcm(&mut m,100,true,&out.join("dry.s16le"));
    // A stale generation/duplicate ACK must neither be accepted nor retire a healthy idle session.
    advance(&mut m,751);assert_eq!(unsafe{pair_receive(1,ack.as_ptr(),ack.len(),now(&m))},0);assert_eq!(flags(),15);
    assert_eq!(unsafe{pair_touch(0,80,220,1,now(&m))},0);
    unsafe{pair_touch_close()};relay.control("DROP",now(&m),"DROP");
    advance(&mut m,1000);relay.control("EARLY",now(&m),"GUARD");
    advance(&mut m,650);relay.control("OPEN",now(&m),"OPEN");
    assert_eq!(unsafe{pair_touch_open(2,82,now(&m))},1);
    assert!(pump(&mut m,&mut relay,2,&mut busy,&mut prior).is_some());assert_eq!(flags(),7);
    // Previously captured real ACK injected at the relay boundary.
    // Not a claim of a naturally delayed target USB packet.
    assert!(relay.bytes("STALE",now(&m),&ack,"STALE").is_empty());
    assert_eq!(unsafe{pair_receive(1,ack.as_ptr(),ack.len(),now(&m))},0);
    assert_eq!(unsafe{pair_touch(2,80,220,1,now(&m))},0);
    assert_eq!(unsafe{pair_touch(2,80,220,2,now(&m))},0);
    let _=transact(&mut m,&mut relay,2,200,1,&mut busy);
    pcm(&mut m,100,true,&out.join("recovered.s16le"));
    press(&mut m,"HOME");advance(&mut m,100);pcm(&mut m,100,false,&out.join("home.s16le"));
    relay.control("DROP",now(&m),"DROP");relay.finish();
    println!("PASS shared DRY/RAIN touch capture, actual paired C++ codec, authenticated TCP and target virtual USB; BUSY count={busy}; full FIFO coverage={}",if busy>0{"REACHED"}else{"NOT_REACHED"});
}
