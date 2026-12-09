# -*- coding: utf-8 -*-
"""Runtime paths for source checkouts and PyInstaller bundles.

- app_dir():   where user data (keys, registry, DB, settings) lives.
- resource_dir(): read-only bundled resources (templates, C# sources, docs).
"""
import os
import sys


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_dir():
    if getattr(sys, "frozen", False):
        return os.path.abspath(getattr(sys, "_MEIPASS", app_dir()))
    return app_dir()


def module_dir():
    return os.path.join(resource_dir(), "模块")
