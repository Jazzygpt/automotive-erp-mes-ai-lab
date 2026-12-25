# Stock check + delivery agent (zebline-check) and the robot (zebline-robot) in one worker.
FROM zebline-check
RUN apt-get update \
 && apt-get install -y --no-install-recommends libegl1 libgl1-mesa-dri libglx-mesa0 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=zebline-robot /usr/local/bin/micromamba /usr/local/bin/
COPY --from=zebline-robot /opt/robot /opt/robot
COPY rescan.py add_rescan_tab.py page.html route.js reply.js failed.js /opt/rescan/
ENV MAMBA_ROOT_PREFIX=/opt/mamba
ENTRYPOINT ["python3", "-u"]
