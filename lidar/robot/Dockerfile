# Adds what ROS 2 Jazzy, Nav2 and Gazebo need to the lidar image, so the existing rack and detector are reused.
FROM zebline-lidar
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl bzip2 libegl1 libgl1-mesa-dri libglx-mesa0 \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL --retry 5 https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2 \
  | tar -xj -C /usr/local bin/micromamba
ENV MAMBA_ROOT_PREFIX=/opt/mamba
# ROS itself is NOT put in the image: packing thousands of files into one layer took 70 minutes on a laptop
# and then failed. setup_ros.sh installs it once into the Docker volume "zebline-ros" instead.
COPY . /opt/robot/
ENTRYPOINT ["micromamba", "run", "-n", "ros", "python", "-u"]
CMD ["/opt/robot/run_robot.py", "R2C1"]
