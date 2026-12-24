from glob import glob

from setuptools import find_packages, setup


package_name = 'innex_localisation'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
        ('share/' + package_name + '/launch', glob('launch/*.launch.xml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='KJdotIO',
    maintainer_email='98490529+KJdotIO@users.noreply.github.com',
    description='LiDAR odometry, AprilTag detection and arena localisation for INNEX-1.',
    license='Apache-2.0',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'arena_pose_node = innex_localisation.arena_pose_node:main',
            'lidar_odometry_node = innex_localisation.lidar_odometry_node:main',
        ],
    },
)
