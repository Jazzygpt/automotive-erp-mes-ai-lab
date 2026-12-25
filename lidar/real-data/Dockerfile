FROM zebline-lidar
WORKDIR /src/real
COPY CMakeLists.txt real_detect.cpp ./
RUN cmake -S . -B build && cmake --build build && cp build/real_detect /usr/local/bin/
COPY exam_real.py /usr/local/bin/exam_real.py
ENTRYPOINT ["python3", "/usr/local/bin/exam_real.py"]
