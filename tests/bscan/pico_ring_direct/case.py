# The rings of pico_ring, counted without the chip's dividers: the same six rings in the same
# macrocells, and in place of each ring's four T flip-flops one output that shows the ring's
# last stage on the same pin of the Pico. The rings ran at 17 to 30 MHz in pico_ring, which the
# Pico's counter counts edge by edge (it does up to 41.67 MHz: pico/README.txt).
#
# What this is for: a divider that lost an edge, or took a ringing edge twice, would give
# pico_ring a wrong frequency without a sign of it. Here nothing divides: sixteen times the
# count of pico_ring has to be the count here. (The ring's last stage has one more place to go
# to in both designs, a divider's clock there and the output's term here.)
#
# The outcomes are those of pico_ring, for the ring itself.

from util.bscancase import load

ring, _ = load('pico_ring')


def design(d):
    nodes = ring.rings(d)
    for name, (_, _, pin, _) in ring.RINGS.items():
        d.macrocell(pin)
        d.term(pin, 'PT1', nodes[name])


CASES = [ring.case(name, divided=1, prefix='ring_direct') for name in ring.RINGS]
