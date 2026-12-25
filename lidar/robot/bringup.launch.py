"""Starts the simulated warehouse and everything the robot needs to drive in it."""
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

HERE = Path(__file__).parent


def start(context):
    folder = Path(LaunchConfiguration("folder").perform(context))
    params = [str(HERE / "nav2.yaml")]
    drive = ["map_server", "amcl", "planner_server", "controller_server", "behavior_server", "bt_navigator"]
    package = {"map_server": "nav2_map_server", "amcl": "nav2_amcl", "planner_server": "nav2_planner",
               "controller_server": "nav2_controller", "behavior_server": "nav2_behaviors",
               "bt_navigator": "nav2_bt_navigator"}
    # Where each lidar sits on the robot (must match make_world.py)
    mounts = {"scan": ["--z", "0.175"], "rack_scan": ["--z", "1.4", "--roll", "1.570796", "--yaw", "1.570796"]}
    stop = {"on_exit": Shutdown(reason="a part of the simulation stopped")}   # never carry on half broken
    return [
        ExecuteProcess(cmd=["gz", "sim", "-s", "-r", "--headless-rendering", "-v", "1", str(folder / "world.sdf")],
                       output="log", **stop),
        Node(package="ros_gz_bridge", executable="parameter_bridge", arguments=[
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist",
            "/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry",
            "/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V",
            "/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            "/rack_scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            "/model/robot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V"], **stop),
        *[Node(package="tf2_ros", executable="static_transform_publisher", name=f"mount_{name}",
               arguments=[*pose, "--frame-id", "base_link", "--child-frame-id", name]) for name, pose in mounts.items()],
        *[Node(package=package[n], executable=n, name=n,
               parameters=params + ([{"yaml_filename": str(folder / "map.yaml")}] if n == "map_server" else []), **stop)
          for n in drive],
        Node(package="nav2_lifecycle_manager", executable="lifecycle_manager", name="lifecycle_manager",
             parameters=[{"use_sim_time": True, "autostart": True, "node_names": drive, "bond_timeout": 20.0}]),
    ]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument("folder"), OpaqueFunction(function=start)])
