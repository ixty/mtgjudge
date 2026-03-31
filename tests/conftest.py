"""
Ensure the project root is on sys.path so tests can import top-level modules
(config, tools, agents, …) regardless of how pytest is invoked.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
