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
             true, --secure as well (the vendor's Program/Verify/Secure).
             The operation of the database (`jtag.flow.operations`,
             docs/schema.rst) that this is: the same name with every hyphen
             as an underscore ("blank-check" is `blank_check`, "read-ues" is
             `read_ues`, "verify-secure" is `verify_secure`), except that
             "program" with "secure": true is `program_secure`. "secure" is
             given with no other operation.
  jed        the JED file, for the operations that take one
  vendor     "writes":  it wrote an SVF file; `sha256` is the SHA-256 of the
                        bytes of that file without two of its lines (see
                        "The digest" below)
             "refuses": it wrote no SVF file (it showed a message box, or
                        was gone once it had opened the chain)
             "garbage": it took the file and wrote something that is no
                        conversion of it (not held to be the same on every
                        run, so no digest is kept)
  fuseconv   "same":    fuseconv writes that file: its file gives the same
                        digest (see "The digest" below)
             "refuses": fuseconv refuses the input
  note       what the case is for

The digest. An SVF file here is a sequence of lines that each end with CR LF.
The digest of a file is the SHA-256 of all of its bytes, in order, except the
bytes of

  * the first line that contains `SVF file written by`, and
  * the first line that contains `//  Created on: `,

each with its CR LF, where the file has such a line. A file of the vendor
software has both: they are its first line and its second (the writer and the
date). A file of fuseconv has only the first of the two, as its first line, and
no line with a date: only that one line is left out of it, and its second line
(`//  SVF Rev. D  `) is hashed like every other. What is hashed is then the same
bytes for both: from `//  SVF Rev. D  ` CR LF to the end of the file.

`python3 -m util.atmispvec` runs the vendor software on every case again (it
needs what `python3 -m util.atmisp` needs: docs/tools/atmisp.rst) and compares;
with --update it records what the vendor software did. A new case is a new
entry with `"vendor": "writes"` and no digest, and a run with --update.
