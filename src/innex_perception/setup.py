from glob import glob

from setuptools import find_packages, setup


package_name = 'innex_perception'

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
    description='Terrain hazard and obstacle perception for INNEX-1.',
    license='Apache-2.0',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'hazard_detector = innex_perception.hazard_detector:main',
        ],
    },
)
