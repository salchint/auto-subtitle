from setuptools import setup, find_packages

setup(
    version="1.2",
    name="auto_subtitle",
    packages=find_packages(),
    py_modules=["auto_subtitle"],
    author="Thomas Strunz",
    install_requires=[
        'faster-whisper',
        'ffmpeg-python',
        'numpy',
    ],
    extras_require={
        # NVIDIA's library for running Whisper on the graphics card
        'gpu': ['nvidia-cublas-cu12'],
        'gui': ['PySide6-Essentials'],
    },
    description="Automatically generate and embed subtitles into your videos",
    entry_points={
        'console_scripts': ['auto_subtitle=auto_subtitle.cli:main'],
        'gui_scripts': ['auto_subtitle_gui=auto_subtitle.gui:main [gui]'],
    },
    include_package_data=True,
    package_data={'auto_subtitle': ['fonts/*']},
)
