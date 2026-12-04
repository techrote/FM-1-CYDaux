// SPDX-License-Identifier: MIT
// Opt-in, command-driven actual virtual target evaluator. No physical route.
use super::*;
const HELP: &str = "COMMANDS play home connect disconnect dry rain capture <1..1000 ms> status quit";
fn drop_link(m:&Machine, relay:&mut Relay, active:&mut bool, dropped:&mut Option<u32>) {
    if *active {
        unsafe { pair_touch_close() };
        relay.control("DROP",now(m),"DROP");
        *active=false;
        *dropped=Some(now(m));
        println!("LINK disconnected");
    }
}
fn capture(m:&mut Machine, ms:u64, out:&Path, index:usize) {
    let start=m.soc.periph.audio.len();
    advance(m,ms);
    let p=&m.soc.periph.audio[start..];
    assert!(!p.is_empty() && p.len()%2==0,"expected stereo PCM");
    let size=u32::try_from(p.len()*2).expect("bounded PCM");
    let name=format!("take-{index:03}.wav");
    let mut f=fs::File::create(out.join(&name)).unwrap();
    f.write_all(b"RIFF").unwrap();
    f.write_all(&(36+size).to_le_bytes()).unwrap();
    f.write_all(b"WAVEfmt ").unwrap();
    f.write_all(&16u32.to_le_bytes()).unwrap();
    f.write_all(&1u16.to_le_bytes()).unwrap();
    f.write_all(&2u16.to_le_bytes()).unwrap();
    f.write_all(&44100u32.to_le_bytes()).unwrap();
    f.write_all(&176400u32.to_le_bytes()).unwrap();
    f.write_all(&4u16.to_le_bytes()).unwrap();
    f.write_all(&16u16.to_le_bytes()).unwrap();
    f.write_all(b"data").unwrap();
    f.write_all(&size.to_le_bytes()).unwrap();
    for sample in p { f.write_all(&sample.to_le_bytes()).unwrap(); }
    f.flush().unwrap();
    println!("CAPTURE {name} values={} nonzero={}",p.len(),p.iter().filter(|s|**s!=0).count());
}
pub(super) fn run(m:&mut Machine,out:&Path) {
    fs::create_dir_all(out).unwrap();
    let mut relay=Relay::new();
    let (mut active,mut dropped)=(false,None);
    let (mut generation,mut ticket,mut last_activity)=(0u32,0u32,0u32);
    let (mut busy,mut index)=(0usize,0usize);
    println!("ECOPHON virtual target; step-clock audition; no live telemetry or remote panic");
    println!("{HELP}");
    std::io::stdout().flush().unwrap();
    // Bound both command count and cumulative captured/advanced virtual time.
    for line in std::io::stdin().lock().lines().take(256) {
        let line=line.expect("console input");
        if line.len()>128 { println!("REFUSED input too long"); std::io::stdout().flush().unwrap(); continue; }
        if active && now(m).wrapping_sub(last_activity)>=1100 {
            drop_link(m,&mut relay,&mut active,&mut dropped);
            println!("LINK idle retirement; explicit reconnect required");
        }
        let words:Vec<_>=line.split_whitespace().collect();
        match words.as_slice() {
            ["quit"] => break,
            ["help"] => println!("{HELP}"),
            ["connect"] => {
                if active { println!("LINK already connected"); }
                else {
                    if let Some(t)=dropped {
                        let elapsed=now(m).wrapping_sub(t);
                        if elapsed<1650 {advance(m,u64::from(1650-elapsed));}
                    }
                    generation+=1;
                    ticket=0;
                    relay.control("OPEN",now(m),"OPEN");
                    assert_eq!(unsafe{pair_touch_open(generation,80+generation,now(m))},1);
                    let mut prior=None;
                    assert!(pump(m,&mut relay,generation,&mut busy,&mut prior).is_some());
                    assert_eq!(flags(),7);
                    active=true;
                    last_activity=now(m);
                    println!("LINK ready generation={generation}");
                }
            }
            ["disconnect"] => drop_link(m,&mut relay,&mut active,&mut dropped),
            ["play"]|["home"] => {
                drop_link(m,&mut relay,&mut active,&mut dropped);
                let key=if words[0]=="play" {"PLAY"} else {"HOME"};
                press(m,key);
                println!("LOCAL {key}");
            }
            ["dry"]|["rain"] => {
                if !active {println!("REFUSED disconnected; connect first");}
                else {
                    ticket+=1;
                    let x=if words[0]=="dry" {80} else {200};
                    transact(m,&mut relay,generation,x,ticket,&mut busy);
                    last_activity=now(m);
                    let outcome=unsafe{pair_outcome()};
                    let label=if outcome==3 {"APPLIED"} else {"UNCHANGED"};
                    println!("RECEIPT {} generation={generation} ticket={ticket} {label} acknowledged",words[0]);
                }
            }
            ["status"] => {
                if active {
                    println!("STATUS ready={} idle={} last_ack={} ticket={} outcome={} (historical receipt; not live telemetry)",
                        flags()&2!=0,flags()&4!=0,flags()&8!=0,unsafe{pair_ticket()},unsafe{pair_outcome()});
                } else { println!("STATUS disconnected; no live telemetry"); }
            }
            ["capture",ms] => match ms.parse::<u64>() {
                Ok(n) if (1..=1000).contains(&n) => {index+=1;capture(m,n,out,index);}
                _ => println!("REFUSED capture duration must be 1..1000 ms"),
            },
            _ => println!("REFUSED unknown command"),
        }
        std::io::stdout().flush().unwrap();
    }
    drop_link(m,&mut relay,&mut active,&mut dropped);
    relay.finish();
    println!("END virtual console; BUSY count={busy}");
}
