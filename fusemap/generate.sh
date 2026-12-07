#!/bin/sh -ex
# Regenerate the JED<>SVF mappings of fusemap/ with the vendor programming software
# (util.atmisp; see docs/tools/atmisp.rst for what it needs). With no arguments, all three
# devices; otherwise the devices given (atf1502as, atf1504as, atf1508as).

root=$(cd $(dirname $0)/.. && pwd)
export PYTHONPATH=${root}
work=${root}/work/fusemap
mkdir -p ${work}
for device in ${@:-atf1502as atf1504as atf1508as}; do
  case ${device} in
    atf1502as) count=16808;;
    atf1504as) count=34192;;
    atf1508as) count=74136;;
    *) echo "unknown device ${device}" >&2; exit 1;;
  esac
  rm -f ${work}/${device}_*
  python3 -m util.patgen ${count} ${work}/${device}
  python3 -m util.atmisp -j ${JOBS:-4} ${work}/${device}_*.jed
  python3 -m util.patmatch ${count} ${work}/${device} \
    ${root}/fusemap/${device}_jed2svf.csv ${root}/fusemap/${device}_svf2jed.csv
done
