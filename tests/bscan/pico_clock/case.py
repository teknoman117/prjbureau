# A clock at speed, from outside: the bench's Pico on pin 81, the third global clock (GCLK3).
# The boundary register gives a design one edge for a scan; whether a register counts every
# edge of a real clock it cannot ask.
#
#   an eight-bit counter on GCLK3, reset by PT3 = pin 48 (the boundary register), on pins 41,
#   40, 39, 37, 36, 35, 34, 31 (bit 0 first): every bit is a T flip-flop of the AND of the bits
#   below it (xor_b_mux ff_qn, xor_invert on). The Pico sends an exact number of pulses; the
#   counter has to hold that number (modulo 256).
#
#   a D flip-flop on GCLK3 with pin 44 as its data (pin 30).
#
#   seen from the Pico, with the design running (the boundary register out of the way): pin 12
#   has the complement of pin 81 itself, pin 24 the complement of bit 0 (half the clock), pin 15
#   that of bit 3 (a sixteenth). The Pico counts their edges while it sends a clock: the count
#   of the firmware against a source that is known, and the chip dividing at speed.

from util.bscancase import Case

A, R, CLOCK = 44, 48, 81
BITS = [41, 40, 39, 37, 36, 35, 34, 31]
FF = 30
SEEN_CLOCK, SEEN_BIT0, SEEN_BIT3 = 12, 24, 15


def design(d):
    d.glob('GCLK3', mux='M128_PAD', invert='off')
    names = []
    for pin in BITS:
        name = d.macrocell(pin, o_mux='sync', fb_mux='sync', xor_b_mux='ff_qn', xor_invert='on',
                           pt4_func='ce', gclk_mux='GCLK3')
        d.term(pin, 'PT1', *(d.fb(lower) for lower in names))       # no bit below: constantly 1
        d.term(pin, 'PT4')                                          # the clock enable: 1
        d.term(pin, 'PT3', d.net(R))
        names.append(name)
    d.macrocell(FF, o_mux='sync', pt4_func='ce', gclk_mux='GCLK3')
    d.term(FF, 'PT1', '!' + d.net(A))
    d.term(FF, 'PT4')
    for pin, signal in ((SEEN_CLOCK, d.net(CLOCK)), (SEEN_BIT0, d.fb(names[0])),
                        (SEEN_BIT3, d.fb(names[3]))):
        d.macrocell(pin)
        d.term(pin, 'PT1', signal)


def counted(name, count, hz, text):
    value = count % 256
    return Case(name, f"{count} pulses at {text} on the third global clock pin: does an "
                f"eight-bit counter count every one?",
                A=f"yes: it holds {value}", B="no: it holds 0",
                steps=[
                    ('drive', {A: 0, R: 0}), ('pico_drive', {CLOCK: 0}), ('pulse', R),
                    ('check', {pin: 0 for pin in BITS}),
                    ('pico_pulses', CLOCK, count, hz),
                    ('read', {pin: {'A': (value >> bit) & 1, 'B': 0}
                              for bit, pin in enumerate(BITS)}),
                ])


def seen(name, pin, hz, divided, text):
    window = 100_000
    expected = hz * window // 1_000_000 // divided
    return Case(name, f"With a clock of {text} from the Pico and the design running: how many "
                f"edges does the Pico count on pin {pin} in 100 ms"
                f"{'' if divided == 1 else f' (the clock divided by {divided})'}?",
                A=f"{expected}, to half a percent", B="none",
                steps=[
                    ('release',), ('pico_drive', {CLOCK: 0}),
                    ('pico_count_check', pin, window, (0, 0)),
                    ('pico_clock', CLOCK, hz),
                    ('pico_count', pin, window,
                     {'A': (expected * 995 // 1000, expected * 1005 // 1000 + 1), 'B': (0, 0)}),
                    ('pico_release',),
                ])


CASES = [
    counted('pico_pulses_1', 1, 1_000, "1 kHz"),
    counted('pico_pulses_5', 5, 100_000, "100 kHz"),
    counted('pico_pulses_200', 200, 1_000_000, "1 MHz"),
    counted('pico_pulses_1000_10mhz', 1000, 10_000_000, "10 MHz"),
    counted('pico_pulses_100001_20mhz', 100_001, 20_833_333, "20.8 MHz"),
    counted('pico_pulses_250003_31mhz', 250_003, 31_250_000, "31.25 MHz"),
    Case('pico_ff_edge', "A flip-flop on the third global clock, its data from pin 44: does it "
         "load on a pulse of the Pico?",
         A="yes", B="no: it keeps what it had",
         steps=[
             ('drive', {A: 0, R: 0}), ('pico_drive', {CLOCK: 0}),
             ('pico_pulses', CLOCK, 1, 1_000_000), ('check', {FF: 0}),
             ('drive', {A: 1}), ('check', {FF: 0}),
             ('pico_pulses', CLOCK, 1, 1_000_000), ('read', {FF: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}), ('pico_pulses', CLOCK, 1, 1_000_000),
             ('read', {FF: {'A': 0, 'B': 0}}),
         ]),
    seen('pico_clock_seen_1mhz', SEEN_CLOCK, 1_000_000, 1, "1 MHz"),
    seen('pico_clock_seen_10mhz', SEEN_CLOCK, 10_000_000, 1, "10 MHz"),
    seen('pico_clock_halved_10mhz', SEEN_BIT0, 10_000_000, 2, "10 MHz"),
    seen('pico_clock_sixteenth_31mhz', SEEN_BIT3, 31_250_000, 16, "31.25 MHz"),
]
