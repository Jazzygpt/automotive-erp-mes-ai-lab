//! Edge agent: the delivery driver between the lidar detector and the MES.
//!
//!   inbox folder -> check -> save to disk -> send over MQTT -> wait for signature
//!
//! A result is only marked delivered when the receiver says it is STORED.
//! The broker saying "I got the message" is not enough.
mod outbox;
mod scan;

use outbox::{Outbox, Saved};
use rumqttc::{Client, Event, MqttOptions, Packet, QoS};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::time::{Duration, Instant};
use std::{env, fs, thread};

type AnyError = Box<dyn std::error::Error>;

const BATCH: u32 = 25; // most results in flight at once

/// News from the network thread.
enum News {
    Ready,             // connected and listening for signatures
    Lost,              // connection dropped
    Delivered(String), // signature received for this event ID
}

fn setting(name: &str, default: &str) -> String {
    env::var(name).unwrap_or_else(|_| default.to_string())
}

fn main() -> Result<(), AnyError> {
    let inbox = PathBuf::from(setting("INBOX", "inbox"));
    let rejected = PathBuf::from(setting("REJECTED", "rejected"));
    let topic = setting("MQTT_TOPIC", "factory/lab/cell01/lidar/result");
    let ack_topic = setting("MQTT_ACK_TOPIC", "factory/lab/cell01/lidar/ack");
    let retry = Duration::from_secs_f64(setting("RETRY_SECONDS", "5").parse()?);
    fs::create_dir_all(&inbox)?;
    fs::create_dir_all(&rejected)?;
    let outbox = Outbox::open(Path::new(&setting("OUTBOX_DB", "outbox.sqlite3")))?;
    println!("Started. {} result(s) waiting from last time", outbox.count_waiting()?);

    let mut options = MqttOptions::new(
        setting("MQTT_CLIENT_ID", "zebline-lidar-edge"),
        setting("MQTT_HOST", "localhost"),
        setting("MQTT_PORT", "1883").parse()?,
    );
    options.set_keep_alive(Duration::from_secs(5));
    options.set_max_packet_size(256 * 1024, 256 * 1024);
    if let Ok(user) = env::var("MQTT_USERNAME") {
        options.set_credentials(user, setting("MQTT_PASSWORD", ""));
    }
    let (client, connection) = Client::new(options, 100);
    let (tell, news) = channel();
    let listener = client.clone();
    thread::spawn(move || listen(connection, listener, ack_topic, tell));

    run(&inbox, &rejected, &outbox, &client, &topic, retry, news)
}

/// Main loop: collect new results, send what is waiting, record signatures.
fn run(
    inbox: &Path,
    rejected: &Path,
    outbox: &Outbox,
    client: &Client,
    topic: &str,
    retry: Duration,
    news: Receiver<News>,
) -> Result<(), AnyError> {
    let mut online = false;
    let mut last_sent: HashMap<String, Instant> = HashMap::new();
    loop {
        collect(inbox, rejected, outbox)?;

        if online {
            for (id, event) in outbox.waiting(BATCH)? {
                if last_sent.get(&id).is_some_and(|t| t.elapsed() < retry) {
                    continue; // sent recently, give the receiver time to answer
                }
                if client.try_publish(topic, QoS::AtLeastOnce, false, event).is_err() {
                    break; // queue full: try again on the next pass
                }
                last_sent.insert(id, Instant::now());
            }
        }

        // Wait briefly for news, then handle everything that has arrived
        let mut next = news.recv_timeout(Duration::from_millis(100)).ok();
        while let Some(item) = next {
            match item {
                News::Ready => {
                    println!("Connected. {} waiting to send", outbox.count_waiting()?);
                    online = true;
                    last_sent.clear(); // send again straight away
                }
                News::Lost => {
                    if online {
                        println!("Connection lost. Keeping results safe on disk");
                    }
                    online = false;
                }
                News::Delivered(id) => {
                    last_sent.remove(&id);
                    if outbox.confirm(&id)? {
                        println!("Delivered {id}");
                    }
                }
            }
            next = news.try_recv().ok();
        }
    }
}

/// Pick up result files. A file is removed only AFTER it is safely in the logbook,
/// so a crash at any point leaves at least one copy.
fn collect(inbox: &Path, rejected: &Path, outbox: &Outbox) -> Result<(), AnyError> {
    let mut files: Vec<PathBuf> = fs::read_dir(inbox)?
        .filter_map(|entry| entry.ok().map(|e| e.path()))
        .filter(|p| p.extension().is_some_and(|x| x == "json"))
        .collect();
    files.sort();
    for file in files {
        let problem = match fs::read(&file) {
            Err(e) => {
                eprintln!("Cannot read {} yet: {e}", file.display());
                continue; // leave it there and try again
            }
            Ok(bytes) => match store(&bytes, outbox)? {
                Ok(()) => None,
                Err(reason) => Some(reason),
            },
        };
        match problem {
            None => fs::remove_file(&file)?,
            Some(reason) => {
                eprintln!("Rejected {}: {reason}", file.display());
                fs::rename(&file, rejected.join(file.file_name().unwrap_or_default()))?;
            }
        }
    }
    Ok(())
}

/// Outer error: our disk failed, so stop. Inner error: this scan is bad, so reject it.
fn store(bytes: &[u8], outbox: &Outbox) -> Result<Result<(), String>, AnyError> {
    let scan = match std::str::from_utf8(bytes)
        .map_err(|e| e.to_string())
        .and_then(scan::Scan::parse)
    {
        Ok(scan) => scan,
        Err(reason) => return Ok(Err(reason)),
    };
    let id = scan.event_id();
    let mut event = serde_json::to_value(&scan)?;
    event["event_id"] = id.clone().into();
    Ok(match outbox.save(&id, &event.to_string())? {
        Saved::New | Saved::AlreadyHave => Ok(()),
        Saved::Conflict => Err("same scan ID as an earlier scan, but different contents".into()),
    })
}

/// Network thread: keeps reconnecting and passes news to the main loop.
fn listen(
    mut connection: rumqttc::Connection,
    client: Client,
    ack_topic: String,
    tell: Sender<News>,
) {
    for event in connection.iter() {
        let news = match event {
            Ok(Event::Incoming(Packet::ConnAck(_))) => {
                if client.try_subscribe(&ack_topic, QoS::AtLeastOnce).is_err() {
                    eprintln!("Could not ask for signatures");
                }
                continue;
            }
            Ok(Event::Incoming(Packet::SubAck(_))) => News::Ready,
            Ok(Event::Incoming(Packet::Publish(message))) => {
                match serde_json::from_slice::<serde_json::Value>(&message.payload) {
                    Ok(ack) if ack["stored"] == true => match ack["event_id"].as_str() {
                        Some(id) => News::Delivered(id.to_string()),
                        None => continue,
                    },
                    _ => continue,
                }
            }
            Ok(_) => continue,
            Err(_) => {
                thread::sleep(Duration::from_millis(500));
                News::Lost
            }
        };
        if tell.send(news).is_err() {
            return; // main loop has stopped
        }
    }
}
