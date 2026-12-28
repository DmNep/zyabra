use dbus::arg::{IterAppend, ReadAll};
use dbus::blocking::{BlockingSender, Connection};
use dbus::Message;
use std::time::Duration;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let conn = Connection::new_session()?;
    let proxy = conn.with_proxy("org.kde.keyboard", "/Layouts", Duration::from_millis(1500));
    let list: (Vec<(String, String, String)>,) =
        proxy.method_call("org.kde.KeyboardLayouts", "getLayoutsList", ())?;
    println!("list: {:?}", list.0);
    let mut msg = Message::new_method_call("org.kde.keyboard", "/Layouts", "org.kde.KeyboardLayouts", "getLayout")?;
    let reply = conn.send_with_reply_and_block(msg, Duration::from_millis(1500))?;
    let (layout,): (u32,) = ReadAll::read(&mut reply.iter_init())?;
    println!("layout: {layout}");
    Ok(())
}
