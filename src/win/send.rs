use windows::Win32::UI::Input::KeyboardAndMouse::{
    GetKeyState, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE, VIRTUAL_KEY, VK_CAPITAL, VK_RETURN, VK_TAB,
};

use zyabra::Term;

use super::EXTRA;

pub(super) fn apply(rewrite: zyabra::Rewrite) -> Result<(), String> {
    send_backspaces(rewrite.delete)?;
    send_unicode(&rewrite.insert)?;
    if let Some(term) = rewrite.term {
        send_term(term)?;
    }
    for _ in 0..rewrite.spaces {
        send_unicode(" ")?;
    }
    super::switch_layout(rewrite.switch_to);
    if let Some(on) = rewrite.caps {
        set_caps(on)?;
    }
    Ok(())
}

fn set_caps(on: bool) -> Result<(), String> {
    let lit = unsafe { GetKeyState(VK_CAPITAL.0 as i32) } & 1 != 0;
    if lit != on {
        send_vk(VK_CAPITAL)?;
    }
    Ok(())
}

fn send_term(term: Term) -> Result<(), String> {
    match term {
        Term::Space => send_unicode(" "),
        Term::Enter => send_vk(VK_RETURN),
        Term::Tab => send_vk(VK_TAB),
        Term::Mark(ch) => {
            let mut buf = [0u8; 4];
            send_unicode(ch.encode_utf8(&mut buf))
        }
    }
}

fn send_unicode(text: &str) -> Result<(), String> {
    if text.is_empty() {
        return Ok(());
    }
    let mut inputs = Vec::with_capacity(text.encode_utf16().count() * 2);
    for unit in text.encode_utf16() {
        inputs.push(key_input(VIRTUAL_KEY(0), unit, KEYEVENTF_UNICODE));
        inputs.push(key_input(
            VIRTUAL_KEY(0),
            unit,
            KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
        ));
    }
    send(&inputs)
}

fn send_backspaces(count: usize) -> Result<(), String> {
    if count == 0 {
        return Ok(());
    }
    let mut inputs = Vec::with_capacity(count * 2);
    for _ in 0..count {
        inputs.push(key_input(
            windows::Win32::UI::Input::KeyboardAndMouse::VK_BACK,
            0,
            Default::default(),
        ));
        inputs.push(key_input(
            windows::Win32::UI::Input::KeyboardAndMouse::VK_BACK,
            0,
            KEYEVENTF_KEYUP,
        ));
    }
    send(&inputs)
}

fn send_vk(vk: VIRTUAL_KEY) -> Result<(), String> {
    let inputs = [
        key_input(vk, 0, Default::default()),
        key_input(vk, 0, KEYEVENTF_KEYUP),
    ];
    send(&inputs)
}

fn key_input(
    vk: VIRTUAL_KEY,
    scan: u16,
    flags: windows::Win32::UI::Input::KeyboardAndMouse::KEYBD_EVENT_FLAGS,
) -> INPUT {
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 {
            ki: KEYBDINPUT {
                wVk: vk,
                wScan: scan,
                dwFlags: flags,
                time: 0,
                dwExtraInfo: EXTRA,
            },
        },
    }
}

fn send(inputs: &[INPUT]) -> Result<(), String> {
    if inputs.is_empty() {
        return Ok(());
    }
    let mut offset = 0;
    let mut idle = 0;
    while offset < inputs.len() {
        let rest = &inputs[offset..];
        let sent = unsafe { SendInput(rest, std::mem::size_of::<INPUT>() as i32) } as usize;
        if sent == 0 {
            idle += 1;
            if idle >= 3 {
                return Err("SendInput отправил не все клавиши".into());
            }
            std::thread::sleep(std::time::Duration::from_millis(5));
            continue;
        }
        idle = 0;
        offset += sent;
    }
    Ok(())
}
