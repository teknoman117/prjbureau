//! The firmware of the Raspberry Pi Pico on the boundary-scan bench: a small instrument that the
//! test runner commands over the Pico's USB serial port (`util/benchpico.py`; the commands are
//! in the crate `bench-pico-protocol` beside this one).
//!
//! Twelve GPIOs, 8 to 19, are wired to pins of the CPLD (tests/bscan/bench.json). After a reset
//! every one of them is an input without a pull, and they return to that on `release`, when the
//! host closes the port, and when it has sent nothing for ten seconds: the idle state is one in
//! which the Pico drives nothing and pulls nothing, so that the boundary register and the designs have those pins
//! to themselves whenever the runner is not using the Pico.

#![no_std]
#![no_main]

use core::fmt::Write as _;

use bench_pico_protocol::{self as protocol, Command, Divider};
use embedded_hal::digital::{InputPin, OutputPin, PinState};
use panic_halt as _;
use rp2040_hal as hal;

use hal::clocks::Clock;
use hal::gpio::{DynPinId, FunctionPio0, FunctionSio, OutputEnableOverride, Pin, PullDown, PullNone, PullUp, SioInput, SioOutput};
use hal::pac;
use hal::pio::{
    InstalledProgram, PIOBuilder, PIOExt, PinDir, Running, Rx, StateMachine, StateMachineIndex, Stopped, Tx, UninitStateMachine, PIO0SM2,
    SM0, SM1,
};
use usb_device::bus::UsbBusAllocator;
use usb_device::device::{StringDescriptors, UsbDevice, UsbDeviceBuilder, UsbVidPid};
use usbd_serial::SerialPort;

#[link_section = ".boot2"]
#[used]
pub static BOOT2_FIRMWARE: [u8; 256] = rp2040_boot2::BOOT_LOADER_W25Q080;

/// The Pico's crystal.
const CRYSTAL_HZ: u32 = 12_000_000;
/// After this long without a command every pin is released.
const IDLE_MICROSECONDS: u64 = 10_000_000;
/// The periods of the two generator programs, in cycles of their state machine's clock.
const CLOCK_CYCLES: u32 = 2;
const PULSE_CYCLES: u32 = 4;

type Wired<F> = Pin<DynPinId, F, PullNone>;

/// One of the twelve wired pins, in the one of its uses that it has now.
enum Wire {
    Input(Wired<FunctionSio<SioInput>>),
    PulledUp(Pin<DynPinId, FunctionSio<SioInput>, PullUp>),
    PulledDown(Pin<DynPinId, FunctionSio<SioInput>, PullDown>),
    Output(Wired<FunctionSio<SioOutput>>),
    Generator(Wired<FunctionPio0>),
}

impl Wire {
    /// The pin as an input without a pull. (A change of function cannot fail for these pins;
    /// if it did, the pin would stay what it was.)
    fn released(self) -> Wire {
        match self {
            Wire::Input(pin) => Wire::Input(pin),
            Wire::PulledUp(pin) => Wire::Input(pin.into_pull_type()),
            Wire::PulledDown(pin) => Wire::Input(pin.into_pull_type()),
            Wire::Output(pin) => match pin.try_into_function() {
                Ok(pin) => Wire::Input(pin),
                Err(pin) => Wire::Output(pin),
            },
            Wire::Generator(pin) => match pin.try_into_function() {
                Ok(pin) => Wire::Input(pin),
                Err(pin) => Wire::Generator(pin),
            },
        }
    }

    /// The pin as an input with one of the RP2040's pulls: a load on the pin, not a driver.
    fn pulled(self, up: bool) -> Wire {
        match self.released() {
            Wire::Input(pin) if up => Wire::PulledUp(pin.into_pull_type()),
            Wire::Input(pin) => Wire::PulledDown(pin.into_pull_type()),
            other => other,
        }
    }

    /// The pin driving a level, and never the other level on the way: a pin that is not an
    /// output yet gets the level into its output latch while its driver is held off (the latch
    /// has what the pin drove last).
    fn driving(self, high: bool) -> Wire {
        // an output pin's level cannot fail to be set
        let level = PinState::from(high);
        match self {
            Wire::Output(mut pin) => {
                let _ = pin.set_state(level);
                Wire::Output(pin)
            }
            other => match other.released() {
                Wire::Input(mut pin) => {
                    pin.set_output_enable_override(OutputEnableOverride::Disable);
                    match pin.try_into_function::<FunctionSio<SioOutput>>() {
                        Ok(mut pin) => {
                            let _ = pin.set_state(level);
                            pin.set_output_enable_override(OutputEnableOverride::Normal);
                            Wire::Output(pin)
                        }
                        Err(mut pin) => {
                            pin.set_output_enable_override(OutputEnableOverride::Normal);
                            Wire::Input(pin)
                        }
                    }
                }
                other => other,
            },
        }
    }

    /// The pin handed to the PIO block, for a clock or pulses: it then drives what the block
    /// has for it, which a `Generator` has made low beforehand (`prepared`).
    fn generating(self) -> Wire {
        match self.released() {
            Wire::Input(pin) => match pin.try_into_function() {
                Ok(pin) => Wire::Generator(pin),
                Err(pin) => Wire::Input(pin),
            },
            other => other,
        }
    }

    /// Whether the pin is what it is when the firmware is idle: an input without a pull.
    fn is_released(&self) -> bool {
        matches!(self, Wire::Input(_))
    }

    /// The letter of the pin's use in the answer to `state`.
    fn letter(&self) -> char {
        match self {
            Wire::Input(_) => 'i',
            Wire::PulledUp(_) => 'u',
            Wire::PulledDown(_) => 'd',
            Wire::Output(_) => 'o',
            Wire::Generator(_) => 'g',
        }
    }

    fn is_high(&mut self) -> bool {
        // reading a pin's input cannot fail
        match self {
            Wire::Input(pin) => pin.as_input().is_high(),
            Wire::PulledUp(pin) => pin.as_input().is_high(),
            Wire::PulledDown(pin) => pin.as_input().is_high(),
            Wire::Output(pin) => pin.as_input().is_high(),
            Wire::Generator(pin) => pin.as_input().is_high(),
        }
        .unwrap_or(false)
    }
}

/// A state machine of the PIO block with its program: waiting, made ready for a pin, or
/// driving it.
///
/// The block keeps a level for every pin, which is what the pin drives from the moment it is
/// handed to the block, and which stays what the last program left: a clock that was stopped
/// while high leaves a 1. So a generator is first made ready for its pin (the block's level
/// for it low), then the pin is handed over, then the generator is started. (The other order
/// gave the chip one edge too many: tests/bscan/pico/README.txt.)
enum Generator<I: StateMachineIndex> {
    Idle(UninitStateMachine<(pac::PIO0, I)>, InstalledProgram<pac::PIO0>),
    Ready { machine: StateMachine<(pac::PIO0, I), Stopped>, rx: Rx<(pac::PIO0, I)>, tx: Tx<(pac::PIO0, I)>, gpio: u8 },
    Running { machine: StateMachine<(pac::PIO0, I), Running>, rx: Rx<(pac::PIO0, I)>, tx: Tx<(pac::PIO0, I)>, gpio: u8 },
}

impl<I: StateMachineIndex> Generator<I> {
    /// The pin that it has, if it has one.
    fn gpio(&self) -> Option<u8> {
        match self {
            Generator::Idle(..) => None,
            Generator::Ready { gpio, .. } | Generator::Running { gpio, .. } => Some(*gpio),
        }
    }

    fn stopped(self) -> Self {
        match self {
            Generator::Ready { machine, rx, tx, .. } => {
                let (machine, program) = machine.uninit(rx, tx);
                Generator::Idle(machine, program)
            }
            Generator::Running { machine, rx, tx, .. } => {
                let (machine, program) = machine.uninit(rx, tx);
                Generator::Idle(machine, program)
            }
            idle => idle,
        }
    }

    /// Ready for a pin that is not the PIO block's yet: the block's level for it low, its
    /// direction out.
    fn prepared(self, gpio: u8, divider: Divider) -> Self {
        match self.stopped() {
            Generator::Idle(machine, program) => {
                let (mut machine, rx, tx) = PIOBuilder::from_installed_program(program)
                    .set_pins(gpio, 1)
                    .clock_divisor_fixed_point(divider.integer, divider.fraction)
                    .build(machine);
                machine.set_pins([(gpio, hal::pio::PinState::Low)]);
                machine.set_pindirs([(gpio, PinDir::Output)]);
                Generator::Ready { machine, rx, tx, gpio }
            }
            other => other,
        }
    }

    /// Running, once its pin is the PIO block's.
    fn started(self) -> Self {
        match self {
            Generator::Ready { machine, rx, tx, gpio } => Generator::Running { machine: machine.start(), rx, tx, gpio },
            other => other,
        }
    }
}

/// The USB side: the device and its serial port.
struct Host<'a> {
    device: UsbDevice<'a, hal::usb::UsbBus>,
    serial: SerialPort<'a, hal::usb::UsbBus>,
}

impl Host<'_> {
    fn poll(&mut self) -> bool {
        self.device.poll(&mut [&mut self.serial])
    }

    /// Send a line; give up if the host does not take it.
    fn send(&mut self, line: &[u8]) {
        let mut rest = line;
        for _ in 0..100_000 {
            if rest.is_empty() {
                break;
            }
            self.poll();
            if let Ok(sent) = self.serial.write(rest) {
                rest = &rest[sent..];
            }
        }
        let _ = self.serial.flush();
    }
}

/// A reply, built in place: `ok ...` or `err ...`, one line.
struct Reply {
    bytes: [u8; 96],
    length: usize,
}

impl Reply {
    fn new() -> Self {
        Reply { bytes: [0; 96], length: 0 }
    }

    fn as_bytes(&self) -> &[u8] {
        &self.bytes[..self.length]
    }
}

impl core::fmt::Write for Reply {
    fn write_str(&mut self, text: &str) -> core::fmt::Result {
        let end = self.length + text.len();
        let room = self.bytes.get_mut(self.length..end).ok_or(core::fmt::Error)?;
        room.copy_from_slice(text.as_bytes());
        self.length = end;
        Ok(())
    }
}

/// Everything that a command acts on.
struct Bench {
    /// GPIO8 to GPIO19. An entry is None only while its pin changes its use.
    wires: [Option<Wire>; protocol::WIRED],
    clock: Option<Generator<SM0>>,
    pulses: Option<Generator<SM1>>,
    counter: Option<(UninitStateMachine<PIO0SM2>, InstalledProgram<pac::PIO0>)>,
    timer: hal::Timer,
    system_hz: u32,
}

impl Bench {
    fn now(&self) -> u64 {
        self.timer.get_counter().ticks()
    }

    fn change(&mut self, gpio: u8, to: impl FnOnce(Wire) -> Wire) {
        if let Some(slot) = protocol::index(gpio).and_then(|index| self.wires.get_mut(index)) {
            *slot = slot.take().map(to);
        }
    }

    /// Stop whatever generator drives a pin.
    fn quiet(&mut self, gpio: u8) {
        if self.clock.as_ref().and_then(Generator::gpio) == Some(gpio) {
            self.clock = self.clock.take().map(Generator::stopped);
        }
        if self.pulses.as_ref().and_then(Generator::gpio) == Some(gpio) {
            self.pulses = self.pulses.take().map(Generator::stopped);
        }
    }

    /// Every pin an input without a pull, nothing running.
    fn release(&mut self) {
        self.clock = self.clock.take().map(Generator::stopped);
        self.pulses = self.pulses.take().map(Generator::stopped);
        for slot in &mut self.wires {
            *slot = slot.take().map(Wire::released);
        }
    }

    /// Whether any pin is something else than an input without a pull.
    fn holds_a_pin(&self) -> bool {
        !self.wires.iter().flatten().all(Wire::is_released)
    }

    fn execute(&mut self, command: Command, host: &mut Host<'_>, reply: &mut Reply) {
        // a reply always fits its buffer: the results of write! are not looked at
        match command {
            Command::Identify => {
                let _ = write!(reply, "ok {}", protocol::IDENTITY);
            }
            Command::Input { gpio } => {
                self.quiet(gpio);
                self.change(gpio, Wire::released);
                let _ = write!(reply, "ok");
            }
            Command::Pull { gpio, up } => {
                self.quiet(gpio);
                self.change(gpio, |wire| wire.pulled(up));
                let _ = write!(reply, "ok");
            }
            Command::Output { gpio, high } => {
                self.quiet(gpio);
                self.change(gpio, |wire| wire.driving(high));
                let _ = write!(reply, "ok");
            }
            Command::Read => {
                let _ = write!(reply, "ok ");
                for wire in self.wires.iter_mut().flatten() {
                    let _ = write!(reply, "{}", u8::from(wire.is_high()));
                }
            }
            Command::State => {
                let _ = write!(reply, "ok ");
                for wire in self.wires.iter().flatten() {
                    let _ = write!(reply, "{}", wire.letter());
                }
            }
            Command::Clock { gpio, hz } => {
                match protocol::divider(self.system_hz, CLOCK_CYCLES, hz) {
                    Some(divider) => {
                        self.quiet(gpio);
                        self.clock = self.clock.take().map(Generator::stopped);
                        // the pin that the clock was on before, if another, is an input again
                        self.release_generator_pins();
                        self.clock = self.clock.take().map(|clock| clock.prepared(gpio, divider));
                        self.change(gpio, Wire::generating);
                        self.clock = self.clock.take().map(Generator::started);
                        let _ = write!(reply, "ok {}", divider.hz);
                    }
                    None => {
                        let _ = write!(reply, "err no divider gives that frequency");
                    }
                }
            }
            Command::Pulses { gpio, count, hz } => {
                match protocol::divider(self.system_hz, PULSE_CYCLES, hz) {
                    Some(divider) => {
                        let microseconds = u64::from(count) * 1_000_000 / u64::from(divider.hz);
                        if microseconds > u64::from(protocol::LONGEST_MICROSECONDS) {
                            let _ = write!(reply, "err that would take more than a second");
                            return;
                        }
                        self.quiet(gpio);
                        self.pulses = self.pulses.take().map(Generator::stopped);
                        self.release_generator_pins();
                        self.pulses = self.pulses.take().map(|pulses| pulses.prepared(gpio, divider));
                        self.change(gpio, Wire::generating);
                        let sent = self.send_pulses(count, microseconds, host);
                        // the pin stays low, driven, as a clock that has stopped
                        self.pulses = self.pulses.take().map(Generator::stopped);
                        self.change(gpio, |wire| wire.driving(false));
                        let _ = if sent { write!(reply, "ok {}", divider.hz) } else { write!(reply, "err the pulses did not end in time") };
                    }
                    None => {
                        let _ = write!(reply, "err no divider gives that frequency");
                    }
                }
            }
            Command::Count { gpio, microseconds } => match self.count(gpio, microseconds, host) {
                Some(edges) => {
                    let _ = write!(reply, "ok {edges}");
                }
                None => {
                    let _ = write!(reply, "err the counter is not there");
                }
            },
            Command::Release => {
                self.release();
                let _ = write!(reply, "ok");
            }
            Command::Bootloader => {
                // drive nothing, then hand the board to its boot ROM: it does not come back
                self.release();
                hal::rom_data::reset_to_usb_boot(0, 0);
            }
        }
    }

    /// A pin that the PIO block has and that no generator drives any more: an input again.
    fn release_generator_pins(&mut self) {
        let driven = [self.clock.as_ref().and_then(Generator::gpio), self.pulses.as_ref().and_then(Generator::gpio)];
        for (gpio, slot) in (protocol::FIRST_GPIO..).zip(&mut self.wires) {
            if matches!(slot, Some(Wire::Generator(_))) && !driven.contains(&Some(gpio)) {
                *slot = slot.take().map(Wire::released);
            }
        }
    }

    /// Exactly `count` pulses from the pulse generator, which is ready and has its pin; whether
    /// they ended in time.
    fn send_pulses(&mut self, count: u32, microseconds: u64, host: &mut Host<'_>) -> bool {
        self.pulses = self.pulses.take().map(Generator::started);
        let deadline = self.now() + 2 * microseconds + 10_000;
        let Some(Generator::Running { tx, .. }) = self.pulses.as_mut() else {
            return false;
        };
        // The program takes the number of pulses less one, sends them, and waits for the next
        // number: it has taken this one when the queue is empty, and it has sent the pulses
        // when it then stalls on the empty queue. The flag of that stall stays set once set
        // (it is set from the waiting before this number), so it is cleared when the number
        // has been taken; a state machine that is already waiting again sets it again.
        tx.write(count - 1);
        let mut taken = false;
        loop {
            if !taken && tx.is_empty() {
                tx.clear_stalled_flag();
                taken = true;
            } else if taken && tx.has_stalled() {
                return true;
            }
            if self.timer.get_counter().ticks() > deadline {
                return false;
            }
            host.poll();
        }
    }

    /// The rising edges on a pin in a window. The pin's use is not changed: the PIO block sees
    /// every pin's input.
    fn count(&mut self, gpio: u8, microseconds: u32, host: &mut Host<'_>) -> Option<u32> {
        let (machine, program) = self.counter.take()?;
        let (machine, mut rx, tx) =
            PIOBuilder::from_installed_program(program).in_pin_base(gpio).clock_divisor_fixed_point(1, 0).build(machine);
        let end = self.now() + u64::from(microseconds);
        let machine = machine.start();
        while self.now() < end {
            host.poll();
        }
        let mut machine = machine.stop();
        // the count is in the X register, counted down from all ones: bring it out
        machine.exec_instruction(pio::Instruction {
            operands: pio::InstructionOperands::IN { source: pio::InSource::X, bit_count: 32 },
            delay: 0,
            side_set: None,
        });
        machine.exec_instruction(pio::Instruction {
            operands: pio::InstructionOperands::PUSH { if_full: false, block: false },
            delay: 0,
            side_set: None,
        });
        let left = rx.read();
        self.counter = Some(machine.uninit(rx, tx));
        left.map(|left| u32::MAX - left)
    }
}

#[hal::entry]
fn main() -> ! {
    // the peripherals are there once, at reset: without them there is nothing to do
    let Some(mut peripherals) = pac::Peripherals::take() else {
        loop {
            cortex_m::asm::wfi();
        }
    };
    // the twelve wired pins: inputs without a pull, before anything else
    let sio = hal::Sio::new(peripherals.SIO);
    let pins = hal::gpio::Pins::new(peripherals.IO_BANK0, peripherals.PADS_BANK0, sio.gpio_bank0, &mut peripherals.RESETS);
    let wires = [
        pins.gpio8.into_floating_input().into_dyn_pin(),
        pins.gpio9.into_floating_input().into_dyn_pin(),
        pins.gpio10.into_floating_input().into_dyn_pin(),
        pins.gpio11.into_floating_input().into_dyn_pin(),
        pins.gpio12.into_floating_input().into_dyn_pin(),
        pins.gpio13.into_floating_input().into_dyn_pin(),
        pins.gpio14.into_floating_input().into_dyn_pin(),
        pins.gpio15.into_floating_input().into_dyn_pin(),
        pins.gpio16.into_floating_input().into_dyn_pin(),
        pins.gpio17.into_floating_input().into_dyn_pin(),
        pins.gpio18.into_floating_input().into_dyn_pin(),
        pins.gpio19.into_floating_input().into_dyn_pin(),
    ]
    .map(|pin| Some(Wire::Input(pin)));

    let mut watchdog = hal::Watchdog::new(peripherals.WATCHDOG);
    let Ok(clocks) = hal::clocks::init_clocks_and_plls(
        CRYSTAL_HZ,
        peripherals.XOSC,
        peripherals.CLOCKS,
        peripherals.PLL_SYS,
        peripherals.PLL_USB,
        &mut peripherals.RESETS,
        &mut watchdog,
    ) else {
        loop {
            cortex_m::asm::wfi();
        }
    };
    let timer = hal::Timer::new(peripherals.TIMER, &mut peripherals.RESETS, &clocks);

    // three programs, a state machine each
    let (mut pio, clock_machine, pulse_machine, count_machine, _) = peripherals.PIO0.split(&mut peripherals.RESETS);
    let clock_program = pio::pio_asm!(".wrap_target", "set pins, 1", "set pins, 0", ".wrap");
    let pulse_program =
        pio::pio_asm!(".wrap_target", "pull block", "mov x, osr", "again:", "set pins, 1 [1]", "set pins, 0", "jmp x-- again", ".wrap");
    let count_program = pio::pio_asm!(".wrap_target", "mov x, !null", "again:", "wait 0 pin 0", "wait 1 pin 0", "jmp x-- again", ".wrap");
    let mut bench = Bench {
        wires,
        clock: pio.install(&clock_program.program).ok().map(|program| Generator::Idle(clock_machine, program)),
        pulses: pio.install(&pulse_program.program).ok().map(|program| Generator::Idle(pulse_machine, program)),
        counter: pio.install(&count_program.program).ok().map(|program| (count_machine, program)),
        timer,
        system_hz: clocks.system_clock.freq().to_Hz(),
    };

    let bus = UsbBusAllocator::new(hal::usb::UsbBus::new(
        peripherals.USBCTRL_REGS,
        peripherals.USBCTRL_DPRAM,
        clocks.usb_clock,
        true,
        &mut peripherals.RESETS,
    ));
    let serial = SerialPort::new(&bus);
    let strings = StringDescriptors::default().manufacturer("prjbureau").product("bench pico").serial_number("1");
    // 16c0:27dd is the shared CDC-ACM id of V-USB; the runner knows the board by `id`
    let builder = UsbDeviceBuilder::new(&bus, UsbVidPid(0x16c0, 0x27dd)).device_class(2);
    let device = match builder.strings(&[strings]) {
        Ok(builder) => builder.build(),
        Err(_) => loop {
            cortex_m::asm::wfi();
        },
    };
    let mut host = Host { device, serial };

    let mut line = [0u8; 64];
    let mut length = 0;
    let mut overlong = false;
    let mut last_command = bench.now();
    loop {
        if host.poll() {
            let mut received = [0u8; 64];
            let count = host.serial.read(&mut received).unwrap_or(0);
            for &byte in &received[..count] {
                if byte != b'\n' {
                    match line.get_mut(length) {
                        Some(place) => {
                            *place = byte;
                            length += 1;
                        }
                        None => overlong = true,
                    }
                    continue;
                }
                let mut reply = Reply::new();
                match core::str::from_utf8(&line[..length]) {
                    Ok(_) if overlong => {
                        let _ = write!(reply, "err the line is too long");
                    }
                    Ok(text) => match protocol::parse(text) {
                        Ok(command) => bench.execute(command, &mut host, &mut reply),
                        Err(error) => {
                            let _ = write!(reply, "err {}", error.reason());
                        }
                    },
                    Err(_) => {
                        let _ = write!(reply, "err not text");
                    }
                }
                let _ = reply.write_str("\n");
                host.send(reply.as_bytes());
                length = 0;
                overlong = false;
                last_command = bench.now();
            }
        }
        // nobody there, or nobody talking: drive nothing
        if bench.holds_a_pin() && (!host.serial.dtr() || bench.now() - last_command > IDLE_MICROSECONDS) {
            bench.release();
        }
    }
}
