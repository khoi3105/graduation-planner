from setuptools import find_packages, setup
from Cython.Build import cythonize

packages = find_packages(include=["constraints_engine*", "planner*"])

setup(
    name="computational_thinking_group3",
    packages=packages,
    ext_modules=cythonize(
        ["constraints_engine/**/*.py", "planner/**/*.py"],
        build_dir="build",
        compiler_directives={
            "language_level": "3",
            "boundscheck": False,
            "wraparound": False,
        },
    ),
)
