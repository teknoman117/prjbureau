from util import database, goesurvey, progress


# This step runs nothing: it reads what a chip was asked. The fitter, with the input that it
# gets for the ATF1508AS, takes only 27 of the 162 positions of the six global output enable
# muxes, and those are all that the fuzzers before this one can name. What the other positions
# select was read on a chip, position by position (python3 -m util.goesurvey; the method, its
# controls and the readings are in tests/bscan/goe_survey/), and this step puts into the
# database what those recorded readings say:
#
#   * the mux values that the chip showed: a feedback that two rounds with different codes
#     named, a pad that every round that can move it named;
#   * the fuses that do not program: written 0, they read back 1, in every reading.
#
# It computes both from readings.json alone (goesurvey.database_step) and writes nothing unless
# the readings are consistent: the controls hold (every position that the fitter's runs name
# and that the bench could move was found as named), every position was read in two rounds,
# no two readings of a position contradict each other, and no name is given twice.
#
# What it writes is listed in the device's `measured` node, so that it can be told from what
# the fitter's runs gave and from what the layout rule gives (docs/schema.rst). One chip was
# read. A position that only never or only always enables gets no name from its place in a
# pattern: only from readings (the polarity option on, a code for the macrocell).

readings = goesurvey.load_readings()

with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)
        plain = goesurvey.unmeasured(device)
        device.clear()
        device.update(plain)
        if device_name != readings.get('device'):
            continue
        goesurvey.apply_step(device, goesurvey.database_step(device, readings))
