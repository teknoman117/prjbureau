# 036-jtag: rules for an assistant working on this step

This step derives the node `jtag` of `database.json` (docs/schema.rst, "Node `device['jtag']`")
from SVF files that the vendor programming software (Atmel ATMISP 7.3) writes for inputs the
step makes. How: docs/jtag/as.rst, "How the flows were determined".

## The rule

Nothing reaches `database.json` except through the deterministic analysis in `fuzzer.py`.

- Never edit `database.json`, and never put a fact about a device into `fuzzer.py` as a literal
  (an instruction code, a length, a key, a wait, an address, an order, a part's IDCODE, a step
  list). The constants there say what is asked of the vendor software (`PART_SUFFIXES`,
  `OPERATIONS`, `MAPS`) and how what is found is named (the docstrings of `instructions_of`,
  `wait_name`, `structure`): nothing else may be added to them.
- When the analysis stops (an assertion: a rule did not give exactly one answer), do not make it
  pass by choosing the answer. Find what the files show, and change the method: an input that
  tells two things apart, or a rule, stated in its docstring and in docs/jtag/as.rst.
- A change of a naming or grouping rule changes the database for everyone who reads it: say so
  in docs/schema.rst ("Where each value comes from") and in the commit message, with every key
  and value that differs.
- The same analysis on the same files gives the same node. No clock, no randomness, no order of
  a set or of a directory listing in a decision.
- Only run the vendor software (through `util.atmisp`, without a display). Never look inside it.
  Nothing here is tried on a device.

## What a run writes

Everything is under `work/jtag/DEVICE/` (ignored by git), e.g. `work/jtag/ATF1504AS/`:

| File | What it is |
|---|---|
| `PART/OPERATION.svf` | the vendor software's file for an operation that takes no fuse map (`identify`, `erase`, `blank_check`, `secure`, `verify_secure`, `read_ues`, `read`) |
| `PART/OPERATION-MAP.svf`, `.jed` | the same for `program`, `program_secure` and `verify`, with the fuse map it was given: `zeros`, `ones`, `zeros-g1`, `ones-g1` |
| `patterns/N.svf`, `.jed` | *Program/Verify* of pattern N (fuse i is bit N of i) |
| `*.key`, `*.log` | the request a file was written for (a later run with the same request keeps the file), and the driver's record of the vendor software's messages |
| `jtag.json` | the node as derived |
| `DEVICE_jed2svf.csv`, `DEVICE_svf2jed.csv` | the packing as tables, in the format of `fusemap/` |

The `.svf` and `.log` files are the vendor software's: they stay in `work/`. Never commit them,
copy them elsewhere, or quote more of them than a statement or two. The `.jed` files are fuse
maps made to see what the vendor software writes. Never program one into a device: `zeros`
turns the JTAG pins into user I/O.

## What these files may be used for

Converter code may be written and checked with an assistant's help from them; data may not.

- `util/fuseconv.py`, `util/device.py` and their tests read the node. To write or check them,
  read the files of a run (`python3 -m util.svfinfo FILE` says what one does), and compare what
  `python3 -m util.fuseconv --flow vendor` writes for the same part, operation and fuse map
  with the vendor's file: they are the same from the line `//  SVF Rev. D  ` on.
- A difference found that way is a defect of the converter if `jtag.json` describes the
  vendor's file rightly, and of the analysis in `fuzzer.py` if it does not. It is never fixed in
  the database.
- Tests keep inputs of ours and digests of the vendor's files (`tests/atmisp/`,
  `python3 -m util.atmispvec`), not the files.

## Running it

```
PRJBUREAU_RUNNER=podman PRJBUREAU_JOBS=12 python3 -m util.fuzz --from 036-jtag ATF1502AS ATF1504AS ATF1508AS
python3 -m unittest util.test_fuseconv_as util.test_fuseconv_vendor
```

It needs `ATMISP.exe` and `ftd2xx.dll` in `vendor/` (vendor/README.txt) and the node `idcodes`
(035-idcode). Remove `work/jtag/` to have every file written again.
