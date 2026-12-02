// SPDX-License-Identifier: MIT
// Emulator-only stdio transport adapter. Uses the pinned PLATFORM Machine API.
// Host commands carry unchanged MIDI frames; no new device protocol.
use fm1_soc::machine::{Machine, Options};
use std::io::{self, BufRead, Write};
fn run_to(m:&mut Machine,ms:u64) {
    while m.soc.periph.ms()<ms { m.run(8192).expect("target CPU"); }
}
fn hex(s:&str)->Vec<u8> {
    assert!(s.len()%2==0 && s.len()>=4 && s.len()<=126 && s.is_ascii());
    (0..s.len()).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).expect("hex")).collect()
}
fn main() {
    let args:Vec<String>=std::env::args().collect();
    assert_eq!(args.len(),2,"virtual USB XIP");
    let image=std::fs::read(&args[1]).expect("emulator image");
    let opts=Options{strict:false,jit:true,lcd_timed:true,..Options::default()};
    let mut m=Machine::from_image(image,0x02000120,&opts);
    run_to(&mut m,1100);
    m.soc.usb_plug(); m.soc.usb.audio_record(44100);
    let until=m.soc.periph.ms()+1200; run_to(&mut m,until);
    assert!(m.soc.usb.product().is_some(),"USB enumeration");
    println!("CYDAUX_USB READY {}",m.soc.periph.ms());
    io::stdout().flush().unwrap();
    for line in io::stdin().lock().lines() {
        let line=line.expect("host command");
        let fields:Vec<&str>=line.split_whitespace().collect();
        if fields==["QUIT"] {break;}
        assert_eq!(fields.len(),2);
        match fields[0] {
            "MIDI"=>{
                let bytes=hex(fields[1]);
                assert!(m.soc.usb.midi_take().is_empty(),"stale unsolicited USB response");
                m.soc.usb.midi_send(&bytes);
                let deadline=m.soc.periph.ms()+500;
                let mut response=None;
                while m.soc.periph.ms()<deadline {
                    m.run(8192).expect("target USB");
                    let replies=m.soc.usb.midi_take();
                    if !replies.is_empty() {
                        assert_eq!(replies.len(),1,"ambiguous USB reply");
                        response=replies.into_iter().next(); break;
                    }
                }
                let reply=response.expect("actual USB reply timeout");
                assert!(reply.len()>=15 && reply.len()<=63);
                let encoded:String=reply.iter().map(|b|format!("{b:02x}")).collect();
                println!("CYDAUX_USB MIDI {} {}",m.soc.periph.ms(),encoded);
            },
            "ADVANCE"=>{
                let ms:u64=fields[1].parse().expect("duration");
                assert!((1..=2000).contains(&ms));
                let start=m.soc.periph.audio.len();
                let until=m.soc.periph.ms()+ms; run_to(&mut m,until);
                let audio=&m.soc.periph.audio[start..];
                let tail=&audio[audio.len().saturating_sub(4410)..];
                println!("CYDAUX_USB PCM {} {} {} {}",m.soc.periph.ms(),audio.len(),
                    audio.iter().filter(|v|**v!=0).count(),tail.iter().filter(|v|**v!=0).count());
            },
            _=>panic!("unknown host command"),
        }
        io::stdout().flush().unwrap();
    }
}
