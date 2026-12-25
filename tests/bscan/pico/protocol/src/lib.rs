//! The commands that the firmware of the bench's Raspberry Pi Pico takes, one line each, and
//! the arithmetic of its clock divider. Nothing here touches hardware, so it is tested on the
//! host (`cargo test` in this directory).
//!
//! A line is a command and its arguments, separated by spaces, ended by a line feed. The
//! firmware answers every line with one line: `ok`, with a value where the command has one, or
//! `err` and the reason. GPIO numbers are the RP2040's; only the twelve that are wired to the
//! CPLD are accepted.
//!
//! | line | what it does |
//! |---|---|
//! | `id` | `ok prjbureau-bench-pico 3`: the firmware's name and its version |
//! | `in GPIO` | the pin is an input without a pull (what every pin is after a reset) |
//! | `pull GPIO up` or `down` | the pin is an input with the RP2040's pull-up or pull-down |
//! | `out GPIO LEVEL` | the pin drives 0 or 1 |
//! | `read` | `ok` and the levels of GPIO8 to GPIO19, twelve digits, GPIO8 first |
//! | `state` | `ok` and twelve letters, GPIO8 first: `i` an input without a pull, `u` and `d` an input pulled up or down, `o` an output, `g` a clock or pulses |
//! | `clock GPIO HZ` | a clock on the pin until it is released; `ok` and the frequency it has |
//! | `pulses GPIO COUNT HZ` | exactly COUNT pulses, the pin low before and after; `ok` when done |
//! | `count GPIO MICROSECONDS` | `ok` and the rising edges seen on the pin in that time |
//! | `release` | every pin an input without a pull, nothing running |
//! | `bootsel` | release, then restart in the boot ROM, to take new firmware (no answer) |

#![cfg_attr(not(test), no_std)]

/// What `id` answers after `ok `: the name, and the version of the commands and of what they
/// do (the runner takes a board of one version only).
pub const IDENTITY: &str = "prjbureau-bench-pico 3";

/// The GPIOs that are wired to the CPLD (tests/bscan/bench.json).
pub const FIRST_GPIO: u8 = 8;
pub const LAST_GPIO: u8 = 19;
pub const WIRED: usize = (LAST_GPIO - FIRST_GPIO + 1) as usize;

/// The longest window of `count`, and the most pulses a `pulses` may take to send.
pub const LONGEST_MICROSECONDS: u32 = 1_000_000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Command {
    Identify,
    Input { gpio: u8 },
    Output { gpio: u8, high: bool },
    Pull { gpio: u8, up: bool },
    Read,
    State,
    Clock { gpio: u8, hz: u32 },
    Pulses { gpio: u8, count: u32, hz: u32 },
    Count { gpio: u8, microseconds: u32 },
    Release,
    Bootloader,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ParseError {
    Empty,
    UnknownCommand,
    MissingArgument,
    TooManyArguments,
    NotANumber,
    NotAWiredPin,
    NotALevel,
    NotAPull,
    OutOfRange,
}

impl ParseError {
    /// The reason as the firmware prints it after `err `.
    pub fn reason(self) -> &'static str {
        match self {
            ParseError::Empty => "empty line",
            ParseError::UnknownCommand => "unknown command",
            ParseError::MissingArgument => "an argument is missing",
            ParseError::TooManyArguments => "too many arguments",
            ParseError::NotANumber => "not a number",
            ParseError::NotAWiredPin => "not a pin that is wired to the CPLD (GPIO8 to GPIO19)",
            ParseError::NotALevel => "a level is 0 or 1",
            ParseError::NotAPull => "a pull is up or down",
            ParseError::OutOfRange => "out of range",
        }
    }
}

/// The position of a wired GPIO among the wired ones (GPIO8 is 0).
pub fn index(gpio: u8) -> Option<usize> {
    (FIRST_GPIO..=LAST_GPIO).contains(&gpio).then(|| usize::from(gpio - FIRST_GPIO))
}

pub fn parse(line: &str) -> Result<Command, ParseError> {
    let mut words = line.split_ascii_whitespace();
    let name = words.next().ok_or(ParseError::Empty)?;
    let command = match name {
        "id" => Command::Identify,
        "in" => Command::Input { gpio: gpio(&mut words)? },
        "out" => Command::Output {
            gpio: gpio(&mut words)?,
            high: match number(&mut words)? {
                0 => false,
                1 => true,
                _ => return Err(ParseError::NotALevel),
            },
        },
        "pull" => Command::Pull {
            gpio: gpio(&mut words)?,
            up: match words.next().ok_or(ParseError::MissingArgument)? {
                "up" => true,
                "down" => false,
                _ => return Err(ParseError::NotAPull),
            },
        },
        "read" => Command::Read,
        "state" => Command::State,
        "clock" => Command::Clock { gpio: gpio(&mut words)?, hz: positive(&mut words)? },
        "pulses" => Command::Pulses { gpio: gpio(&mut words)?, count: positive(&mut words)?, hz: positive(&mut words)? },
        "count" => {
            let gpio = gpio(&mut words)?;
            let microseconds = positive(&mut words)?;
            if microseconds > LONGEST_MICROSECONDS {
                return Err(ParseError::OutOfRange);
            }
            Command::Count { gpio, microseconds }
        }
        "release" => Command::Release,
        "bootsel" => Command::Bootloader,
        _ => return Err(ParseError::UnknownCommand),
    };
    match words.next() {
        None => Ok(command),
        Some(_) => Err(ParseError::TooManyArguments),
    }
}

fn number<'a>(words: &mut impl Iterator<Item = &'a str>) -> Result<u32, ParseError> {
    words.next().ok_or(ParseError::MissingArgument)?.parse().map_err(|_| ParseError::NotANumber)
}

fn positive<'a>(words: &mut impl Iterator<Item = &'a str>) -> Result<u32, ParseError> {
    match number(words)? {
        0 => Err(ParseError::OutOfRange),
        value => Ok(value),
    }
}

fn gpio<'a>(words: &mut impl Iterator<Item = &'a str>) -> Result<u8, ParseError> {
    u8::try_from(number(words)?).ok().filter(|&gpio| index(gpio).is_some()).ok_or(ParseError::NotAWiredPin)
}

/// The divider of a PIO state machine, in 1/256, and the frequency that it gives.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Divider {
    pub integer: u16,
    pub fraction: u8,
    pub hz: u32,
}

/// The divider that brings a state machine whose program takes `cycles` of its clock for one
/// period nearest to `hz`, from a system clock of `system_hz`; None if the divider cannot be
/// that small or that large (it is 1 to just under 65536).
pub fn divider(system_hz: u32, cycles: u32, hz: u32) -> Option<Divider> {
    let per_second = u64::from(cycles) * u64::from(hz);
    if per_second == 0 {
        return None;
    }
    let numerator = u64::from(system_hz) * 256;
    let scaled = (numerator + per_second / 2) / per_second;
    if !(256..65536 * 256).contains(&scaled) {
        return None;
    }
    Some(Divider {
        integer: u16::try_from(scaled >> 8).ok()?,
        fraction: (scaled & 0xff) as u8,
        hz: u32::try_from((numerator + u64::from(cycles) * scaled / 2) / (u64::from(cycles) * scaled)).ok()?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn commands() {
        assert_eq!(parse("id"), Ok(Command::Identify));
        assert_eq!(parse("  id \r"), Ok(Command::Identify));
        assert_eq!(parse("in 8"), Ok(Command::Input { gpio: 8 }));
        assert_eq!(parse("out 19 1"), Ok(Command::Output { gpio: 19, high: true }));
        assert_eq!(parse("out 9 0"), Ok(Command::Output { gpio: 9, high: false }));
        assert_eq!(parse("read"), Ok(Command::Read));
        assert_eq!(parse("state"), Ok(Command::State));
        assert_eq!(parse("pull 17 up"), Ok(Command::Pull { gpio: 17, up: true }));
        assert_eq!(parse("pull 17 down"), Ok(Command::Pull { gpio: 17, up: false }));
        assert_eq!(parse("clock 18 1000000"), Ok(Command::Clock { gpio: 18, hz: 1_000_000 }));
        assert_eq!(parse("pulses 18 5 100000"), Ok(Command::Pulses { gpio: 18, count: 5, hz: 100_000 }));
        assert_eq!(parse("count 16 100000"), Ok(Command::Count { gpio: 16, microseconds: 100_000 }));
        assert_eq!(parse("release"), Ok(Command::Release));
        assert_eq!(parse("bootsel"), Ok(Command::Bootloader));
    }

    #[test]
    fn refusals() {
        assert_eq!(parse(""), Err(ParseError::Empty));
        assert_eq!(parse("   "), Err(ParseError::Empty));
        assert_eq!(parse("reboot"), Err(ParseError::UnknownCommand));
        assert_eq!(parse("in"), Err(ParseError::MissingArgument));
        assert_eq!(parse("out 8"), Err(ParseError::MissingArgument));
        assert_eq!(parse("out 8 2"), Err(ParseError::NotALevel));
        assert_eq!(parse("pull 8"), Err(ParseError::MissingArgument));
        assert_eq!(parse("pull 8 sideways"), Err(ParseError::NotAPull));
        assert_eq!(parse("pull 20 up"), Err(ParseError::NotAWiredPin));
        assert_eq!(parse("in eight"), Err(ParseError::NotANumber));
        assert_eq!(parse("in -1"), Err(ParseError::NotANumber));
        assert_eq!(parse("id 1"), Err(ParseError::TooManyArguments));
        assert_eq!(parse("release now"), Err(ParseError::TooManyArguments));
        assert_eq!(parse("clock 18 0"), Err(ParseError::OutOfRange));
        assert_eq!(parse("pulses 18 0 1000"), Err(ParseError::OutOfRange));
        assert_eq!(parse("count 16 1000001"), Err(ParseError::OutOfRange));
        // only the twelve pins that go to the CPLD: not the Pico's LED, not its UART
        for gpio in [0, 1, 7, 20, 25, 28, 255, 256] {
            let line = format!("out {gpio} 1");
            assert_eq!(parse(&line), Err(ParseError::NotAWiredPin), "{line}");
        }
        for gpio in FIRST_GPIO..=LAST_GPIO {
            assert!(parse(&format!("in {gpio}")).is_ok());
            assert_eq!(index(gpio), Some(usize::from(gpio) - 8));
        }
        assert_eq!(WIRED, 12);
    }

    #[test]
    fn dividers() {
        // 125 MHz, a program of two cycles a period: 62.5 MHz undivided
        assert_eq!(divider(125_000_000, 2, 62_500_000), Some(Divider { integer: 1, fraction: 0, hz: 62_500_000 }));
        assert_eq!(divider(125_000_000, 2, 1_000_000), Some(Divider { integer: 62, fraction: 128, hz: 1_000_000 }));
        // the nearest that the 1/256 steps give
        let d = divider(125_000_000, 4, 3_000_000).unwrap();
        assert_eq!((d.integer, d.fraction), (10, 107));
        assert!(d.hz.abs_diff(3_000_000) < 3_000);
        // too fast, too slow
        assert_eq!(divider(125_000_000, 2, 100_000_000), None);
        assert_eq!(divider(125_000_000, 2, 900), None);
        assert!(divider(125_000_000, 2, 954).is_some());
        assert_eq!(divider(125_000_000, 4, 0), None);
    }
}
