#!/bin/sh -ex
# Regenerate the JED<>SVF mappings of fusemap/ with the vendor programming software
# (util.atmisp; see docs/tools/atmisp.rst for what it needs). With no arguments, the three AS
# devices; otherwise the devices given (atf1502as, atf1504as, atf1508as, atf1502be, atf1504be,
# atf1508be).

root=$(cd $(dirname $0)/.. && pwd)
export PYTHONPATH=${root}
work=${root}/work/fusemap
mkdir -p ${work}
for device in ${@:-atf1502as atf1504as atf1508as}; do
  case ${device} in
    atf1502as) count=16808;;
    atf1504as) count=34192;;
    atf1508as) count=74136;;
    atf1502be) count=16814;;
    atf1504be) count=34198;;
    atf1508be) count=74146;;
    *) echo "unknown device ${device}" >&2; exit 1;;
  esac
  name=$(echo ${device} | tr a-z A-Z)
  case ${device} in
    *be) constants=--constants; reader="-d ${name}";;
    *) constants=; reader=;;
  esac
  rm -f ${work}/${device}_*
  python3 -m util.patgen ${constants} ${count} ${work}/${device}
  python3 -m util.atmisp -d ${name} -j ${JOBS:-4} ${work}/${device}_*.jed
  python3 -m util.patmatch ${reader} ${count} ${work}/${device} \
    ${root}/fusemap/${device}_jed2svf.csv ${root}/fusemap/${device}_svf2jed.csv
done
