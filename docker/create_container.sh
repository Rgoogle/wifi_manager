# 1. 确保旧容器已停止和移除
docker stop ros_dev_env 2>/dev/null; docker rm ros_dev_env 2>/dev/null

# 2. 运行新容器
docker run -d \
    --privileged \
    -v /run/dbus:/run/dbus \
    -v ~/Code:/home/developer/ros_ws \
    -p 2222:22 \
    --name ros_dev_env \
    ros-network-control:noetic
