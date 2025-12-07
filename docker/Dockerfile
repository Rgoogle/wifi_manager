# 基础镜像：ROS Noetic Core (Ubuntu 20.04)
FROM ros:noetic-ros-core

LABEL maintainer="Your Name <your.email@example.com>"

# 1. 设置用户参数
ARG USER_UID=1000
ARG USER_GID=1000

# 2. 安装依赖
USER root
RUN cp /etc/apt/sources.list /etc/apt/sources.list.bak && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal main restricted universe multiverse" > /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-updates main restricted universe multiverse" >> /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-backports main restricted universe multiverse" >> /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-security main restricted universe multiverse" >> /etc/apt/sources.list && \
    apt update && apt install -y \
    dbus-x11 \
    openssh-server \
    sudo \
    build-essential \
    python3-dev \
    network-manager \
    && rm -rf /var/lib/apt/lists/*

# 恢复官方源
RUN mv /etc/apt/sources.list.bak /etc/apt/sources.list && apt update

# 3. 确保 sshd 运行目录存在
RUN mkdir -p /run/sshd && chmod 0755 /run/sshd

# 4. 生成 host keys 并设置权限
RUN ssh-keygen -A && chmod 600 /etc/ssh/ssh_host_*_key

# 5. 创建开发用户
RUN groupadd -g $USER_GID developer && \
    useradd -m -s /bin/bash -u $USER_UID -g $USER_GID developer

# 6. 配置 sudo 和 SSH
RUN echo "developer ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/developer && \
    chmod 0440 /etc/sudoers.d/developer && \
    mkdir -p /home/developer/.ssh && chmod 700 /home/developer/.ssh

# 7. 环境变量
ENV HOME=/home/developer
ENV ROS_DISTRO=noetic
ENV ROS_PACKAGE_PATH=/opt/ros/noetic/share:/home/developer/ros_ws/src

# 8. 切换到非 root 用户
USER developer
WORKDIR /home/developer
RUN mkdir -p /home/developer/ros_ws/src

# 9. 暴露 SSH 端口
EXPOSE 22

# 10. 切回 root 用户启动 sshd
USER root
CMD ["/usr/sbin/sshd", "-D"]

