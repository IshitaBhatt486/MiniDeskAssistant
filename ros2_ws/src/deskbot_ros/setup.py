from glob import glob

from setuptools import find_packages, setup

NODES = ("base", "camera", "detector", "mapping", "navigator", "people", "oled", "phone", "assistant", "dashboard")

setup(
    name="deskbot_ros",
    version="0.1.0",
    packages=find_packages(),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/deskbot_ros"]),
        ("share/deskbot_ros", ["package.xml"]),
        ("share/deskbot_ros/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Desk Assistant Robot",
    maintainer_email="maintainer@example.com",
    description="The desk assistant robot as ROS 2 nodes",
    entry_points={"console_scripts": [f"{n} = deskbot_ros.nodes.{n}:main" for n in NODES]
                  + ["console = deskbot_ros.console:main"]},
)
