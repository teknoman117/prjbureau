I/O buffer options
##################

This document describes macrocell input/output buffer options and global input buffer options.

.. _termination:

Pin termination
===============

ATF15xx CPLDs provide configurable :wiki:`pull-up <Pull-up resistor>`/:wiki:`pull-down <Pull-down resistor>` resistors and :wiki:`bus keeper <Bus-holder>` circuits connected to the pins, collectively called *pin termination* circuits. Available termination types depend on the series and the pin, though it is always possible to turn termination off.

On ATF15xxAS, the device configuration option :fuse:`config.termination <device-termination>` selects the termination (``high_z`` or ``bus_keeper``) for every macrocell at once.

On ATF15xxBE, the macrocell configuration option :fuse:`macrocells[].termination <macrocell-termination>` selects the termination (``high_z``, ``pull_up``, or ``bus_keeper``) individually for each macrocell, and the pin configuration options :fuse:`pins[CLR,CLK1,CLK2,OE1].termination <special-termination>` select the termination (``high_z``, ``pull_up``, ``pull_down``, or ``bus_keeper``) individually for each of the global input pins.

On both series, if the :ref:`special function <jtag_pin_func>` of the JTAG pins is selected, the pin configuration options :fuse:`pins[TMS,TDI].termination <special-termination>` select the termination (``high_z`` or ``pull_up``) individually for each of the JTAG input pins.

The following table describes the possible termination options:

.. |global-inputs| replace:: :pin:`CLR`, :pin:`CLK1`, :pin:`CLK2`, :pin:`OE1`
.. |jtag-inputs| replace:: :pin:`TMS`, :pin:`TDI`

.. table::
   :widths: auto

   ======================= ==== ==== ==== ==== ==== ==== ==== ====
   Series                       ATF15xxAS           ATF15xxBE
   ----------------------- ------------------- -------------------
   Pins                    Hi-Z P-Up P-Dn Keep Hi-Z P-Up P-Dn Keep
   ======================= ==== ==== ==== ==== ==== ==== ==== ====
   :pin:`MCn` (global)     |x|  |o|  |o|  |x|  |-|
   ----------------------- ---- ---- ---- ---- -------------------
   :pin:`MCn` (individual) |-|                 |x|  |x|  |o|  |x|
   ----------------------- ------------------- ---- ---- ---- ----
   |global-inputs|         |o|  |o|  |o|  |o|  |x|  |x|  |x|  |x|
   ----------------------- ---- ---- ---- ---- ---- ---- ---- ----
   |jtag-inputs|\ [#]_     |x|  |x|  |o|  |o|  |x|  |x|  |o|  |o|
   ======================= ==== ==== ==== ==== ==== ==== ==== ====

.. [#] Used when the :ref:`special function <jtag_pin_func>` of the pin is selected; otherwise, pin termination is controlled by the macrocell option, if any.

What the two values do to a pad was read on an ATF1508AS with its I/O supply at 3.3 V (2026-12-23; the cases of ``tests/bscan/pico_keeper``, ``pico_highz`` and ``pico_pins``, in which a Raspberry Pi Pico drives one pad of a design that does not use it, lets go, and reads it again, as does the boundary register):

* With ``bus_keeper`` a pad that was driven to 1 still reads 1 five seconds after everything has let go of it, and one that was driven to 0 still reads 0.
* With ``high_z`` the pad that was driven to 0 still reads 0 after five seconds, and the pad that was driven to 1 reads 0: without the keeper the level is not kept. (It went to 0 on this pin, with the inputs of the chip and of the Pico on it; where it goes is the leakage of whatever is connected.)
* Not asked: whether the four dedicated input pads have a keeper, and what a pad without one reads on another pin or sooner (:ref:`open <bscan-open>`).
* The keeper is weak. With ``bus_keeper``, the pull-down of the Pico's pin (50 to 80 kΩ in the RP2040's datasheet, so 41 to 66 µA at 3.3 V) brings a pad that was left at 1 to 0 within half a second, and its pull-up brings a pad that was left at 0 to 1; with ``high_z`` they do the same. So a keeper holds a pin that nothing drives and nothing loads, and gives way to a load of that size in either direction; how small a load it holds against was not measured.

.. _output_driver:

Output driver type
==================

On ATF15xx CPLDs, every macrocell output buffer can be configured as :wiki:`push-pull <Push-pull output>` or :wiki:`open drain (open collector) <Open collector>`. Setting the macrocell configuration option :fuse:`output_driver` to ``push_pull`` enables both CMOS transistors in the output driver; setting it to ``open_drain`` enables only the NMOS transistor.

.. _slew_rate:

Output slew rate
================

On ATF15xx CPLDs, every macrocell output buffer features individual slew rate control, which may be used to reduce :wiki:`EMI <Electromagnetic interference>` in designs without fast-switching signals. Setting the macrocell configuration option :fuse:`slew_rate` to ``fast`` selects high strength output drivers for maximum performance; setting it to ``slow`` selects low strength output drivers for reducing noise.

On a chip (an ATF1508AS-10 with its I/O supply at 3.3 V, 2026-12-23): of two ring oscillators that differ in nothing but this option, three outputs each in a loop through their own pads, the one with ``slow`` was the slower, by 0.6 ns a stage, on pins that carry no load but the board's traces (:ref:`the rings <timing-rings>`; the datasheets' tables have 3.5 ns between the two at their 35 pF in the document of 2005, and 2.5 ns in that of 2022).

.. _hysteresis:

Input hysteresis
================

.. admonition:: Portability

   This option is present only in BE-series devices.

On ATF15xxBE devices, every macrocell input/output pin and the four global input pins :pin:`CLR`, :pin:`CLK1`, :pin:`CLK2`, :pin:`OE1` can be configured with or without :wiki:`hysteresis`. On these devices, setting the configuration options :fuse:`macrocells[].hysteresis <macrocell-hysteresis>` or :fuse:`pins[].hysteresis <special-hysteresis>` to ``on`` selects the :wiki:`Schmitt trigger` input buffer; setting them to ``off`` selects the simple CMOS input buffer.

.. _io_standard:

I/O standards
=============

.. admonition:: Portability

   This option is present only in BE-series devices with 64 macrocells or more.

Normally, ATF15xx CPLD inputs and outputs follow TTL/LVTTL\ [#ttl]_ or CMOS/LVCMOS\ [#cmos]_ signaling standards. However, BE-series devices starting with ATF1504BE also support SSTL signaling standards.

On these devices, setting the macrocell configuration option :fuse:`io_standard` to ``sstl`` (or erasing the device) selects the differential input buffer (referenced to the :pin:`VREFA` or :pin:`VREFB` pins); setting it to ``lvcmos`` selects the single-ended CMOS input buffer. Pins for the first half of the macrocells are referenced to :pin:`VREFA`, and for the second half of the macrocells to :pin:`VREFB`. If any pin is referenced to :pin:`VREFx`, then that :pin:`VREFx` pin may only be used for the SSTL reference voltage function.

The following table describes the I/O standards that can be used with different devices and configurations:

.. table::
   :widths: auto

   ============= ======= ========= ========== ========= =========
   Standard      Voltage ATF15xxAS ATF15xxASV ATF1502BE ATF15xxBE\ [#be]_
   ============= ======= ========= ========== ========= =========
   TTL output    5 V     |x|       |x|        |x|       |x|
   TTL input     5 V     |x|       |o|        |o|       |o|
   CMOS I/O      5 V     |x|       |o|        |o|       |o|
   LVTTL output  3.3 V   |o|       |x|        |x|       |x|
   LVTTL input   3.3 V   |x|       |x|        |x|       |x|
   LVCMOS I/O    3.3 V   |o|       |x|        |x|       |x|
   SSTL output   3.3 V   |o|       |o|        |x|       |x|
   SSTL input    3.3 V   |o|       |o|        |o|       |x|
   LVCMOS I/O    2.5 V   |o|       |o|        |x|       |x|
   SSTL output   2.5 V   |o|       |o|        |x|       |x|
   SSTL input    2.5 V   |o|       |o|        |o|       |x|
   LVCMOS I/O    1.8 V   |o|       |o|        |x|       |x|
   LVCMOS I/O    1.5 V   |o|       |o|        |x|       |x|
   ============= ======= ========= ========== ========= =========

.. [#ttl] In TTL and LVTTL, V\ :sub:`IL`/V\ :sub:`IH` = 0.8/2.0 V and V\ :sub:`OL`/V\ :sub:`OH` = 0.4/2.4 V.
.. [#cmos] In CMOS and LVCMOS, V\ :sub:`IL`/V\ :sub:`IH` = 30%/70% Vcc and V\ :sub:`OL`/V\ :sub:`OH` = 20%/80% Vcc.
.. [#be] Other than ATF1502BE.
