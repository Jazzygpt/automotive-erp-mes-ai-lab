#!/bin/sh
# Installs the exact versions in ros.lock into /opt/mamba, once. Safe to stop and run again.
want=$(sha256sum /opt/robot/ros.lock | cut -d' ' -f1)
done_file=/opt/mamba/installed
if [ "$(cat $done_file 2>/dev/null)" = "$want" ]; then
    echo "   already installed"
    exit 0
fi
echo "   First time only: downloading about 1.2 GB, then unpacking it."
echo "   If this is interrupted, run the same command again. Finished downloads are kept."
rm -rf $done_file /opt/mamba/envs/ros
( while sleep 20; do echo "   working... $(du -sh /opt/mamba 2>/dev/null | cut -f1) so far"; done ) &
beat=$!
micromamba create -y -q -n ros --file /opt/robot/ros.lock > /tmp/setup.log 2>&1
code=$?
kill $beat
if [ $code -ne 0 ] || [ ! -x /opt/mamba/envs/ros/bin/ros2 ]; then
    tail -15 /tmp/setup.log
    echo "   The robot software did not install. Run the same command again."
    exit 1
fi
micromamba clean -a -y -q > /dev/null 2>&1
echo "$want" > $done_file
echo "   installed"
