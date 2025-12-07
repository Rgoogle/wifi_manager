docker stop ros_dev_env 2>/dev/null; docker rm ros_dev_env 2>/dev/null

docker rmi ros-network-control:noetic
# 获取宿主机用户的 UID 和 GID
DOCKER_USER_UID=$(id -u)
DOCKER_USER_GID=$(id -g)

# 构建镜像
docker build \
    --build-arg USER_UID=$DOCKER_USER_UID \
    --build-arg USER_GID=$DOCKER_USER_GID \
    -t ros-network-control:noetic .
