What the vendor programming software (Atmel ATMISP 7.3) writes for inputs of
ours, for `util/test_fuseconv_vendor.py` to hold `python3 -m util.fuseconv
--flow vendor` to (docs/jtag/as.rst, "The vendor software's flows").

Nothing here was written by the vendor software. The JED files are fuse maps
with random fuses (or, for the `jed_*` cases, files made to see what a reader
does with them), and `vectors.json` describes for each case what the vendor
software did with it when it was asked for the SVF file of a chain of one
device (SVF revision D, TCK 1 us, "Use state reset" on):

  name       the case
  part       the device name chosen in the vendor software
  operation  fuseconv's name of the operation (--operation); with "secure":
             true, --secure as well (the vendor's Program/Verify/Secure)
  jed        the JED file, for the operations that take one
  vendor     "writes":  it wrote an SVF file; `sha256` is the SHA-256 of that
                        file without its first line (which names the writer)
                        and its second (which has the date)
             "refuses": it wrote no SVF file (it showed a message box, or
                        was gone once it had opened the chain)
             "garbage": it took the file and wrote something that is no
                        conversion of it (not held to be the same on every
                        run, so no digest is kept)
  fuseconv   "same":    fuseconv writes that file (the same digest, taken
                        without its first line)
             "refuses": fuseconv refuses the input
  note       what the case is for

`python3 -m util.atmispvec` runs the vendor software on every case again (it
needs what `python3 -m util.atmisp` needs: docs/tools/atmisp.rst) and compares;
with --update it records what the vendor software did. A new case is a new
entry with `"vendor": "writes"` and no digest, and a run with --update.
