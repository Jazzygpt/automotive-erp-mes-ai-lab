FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make cmake libpcl-dev python3 python3-matplotlib \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY CMakeLists.txt rack_sim.cpp slot_detect.cpp ./
RUN cmake -S . -B build && cmake --build build && cp build/rack_sim build/slot_detect /usr/local/bin/
COPY exam.py /usr/local/bin/exam.py
WORKDIR /data
ENTRYPOINT ["python3", "/usr/local/bin/exam.py"]
