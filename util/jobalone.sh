# A job of util.runner that runs alone, in a throwaway container (a GUI program or one that uses
# the registry, or a job whose directory is outside work/): the job's directory, mounted at /job,
# as drive W:, the program, the end of every wine process.
#   bash /opt/prjbureau/jobalone.sh TIMEOUT MARKER PROGRAM [ARG...]
# MARKER, a file in the job's directory, shows that the container sees it (a runner in a
# container must name the directory as the engine's host knows it): without it, status 199.
[ -e "/job/$2" ] || exit 199
rm -f "/job/$2"
ln -sfn /job "$WINEPREFIX/dosdevices/w:"
timeout "$1" wine "${@:3}" 2>/dev/null
status=$?
wineserver -k 2>/dev/null
exit $status
