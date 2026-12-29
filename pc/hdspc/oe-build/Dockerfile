# Mediu de compilare OE-Alliance 5.6 pentru HDSatelit Image (Ubuntu 24.04, ca in instructiunile openATV 7.6).
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y python3-html5lib autoconf automake bison bzip2 chrpath cmake coreutils cpio curl cvs debianutils default-jre default-jre-headless diffstat flex g++ gawk gcc gcc-12 gcc-multilib g++-multilib gettext git gzip help2man info iputils-ping java-common libc6-dev libc6-dev-i386 libglib2.0-dev libncurses-dev libperl4-corelibs-perl libproc-processtable-perl libsdl1.2-dev libserf-dev libtool libxml2-utils make ncurses-bin patch perl pkg-config psmisc python3 python3-git python3-jinja2 python3-pexpect python3-pip python3-setuptools quilt socat sshpass subversion tar texi2html texinfo unzip wget xsltproc xterm xz-utils zip zlib1g-dev zstd fakeroot lz4 git-lfs file locales \
 && apt-get clean
# bitbake cere localizarea en_US.UTF-8 (Makefile: "Please make sure locale 'en_US.UTF-8' is available")
RUN sed -i 's/^# *en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen && locale-gen en_US.UTF-8 && update-locale LANG=en_US.UTF-8
ENV LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
RUN ln -sf /bin/bash /bin/sh && update-alternatives --install /usr/bin/python python /usr/bin/python3 2
# utilizatorul 1000 din imaginea ubuntu:24.04 se numeste "ubuntu"; il redenumim ca fisierele din ~/oe sa fie ale lui adely din WSL
RUN usermod -l hdsbuilder -d /home/hdsbuilder -m ubuntu && groupmod -n hdsbuilder ubuntu
USER hdsbuilder
RUN git config --global user.email "build@hdsatelit.invalid" && git config --global user.name "Monea Software pentru HD Satelit"
WORKDIR /oe
