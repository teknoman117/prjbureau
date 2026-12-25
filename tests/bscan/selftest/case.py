# The design that util.bscan's self-test reads: what do the boundary cells capture and drive?
#
#   high      an output whose sum is empty, with xor_invert off
#   low       the same with xor_invert on
#   loop_out  the complement of a product term that is the complement of loop_in
#   off       a pad that the design does not use
#
# (Whether `high` is 1 and `low` 0 is itself a question: xor.) pins.json names the pins.

from util.bscancase import Case


def design(d):
    d.macrocell(63)
    d.macrocell(64, xor_invert='on')
    d.macrocell(65)
    d.term(65, 'PT1', '!' + d.net(44))


CASES = []
