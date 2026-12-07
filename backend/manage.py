#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import socket
import sys


def _parse_runserver_addr(argv):
    """Extract (host, port) from Django runserver CLI arguments."""
    if 'runserver' not in argv[1:]:
        return None
    idx = argv.index('runserver', 1)
    for arg in argv[idx + 1:]:
        if arg.startswith('-'):
            continue
        if arg.startswith('[') and ']:' in arg:
            host, port_str = arg[1:].split(']:', 1)
            return host, int(port_str)
        if ':' in arg:
            host, port_str = arg.rsplit(':', 1)
            return host or '127.0.0.1', int(port_str)
        if arg.isdigit():
            return '127.0.0.1', int(arg)
        break
    return '127.0.0.1', 8000


def _ensure_runserver_port_available(argv):
    """Fail fast on Windows if another process already holds the runserver port."""
    if os.name != 'nt' or os.environ.get('RUN_MAIN') == 'true':
        return
    addr = _parse_runserver_addr(argv)
    if not addr:
        return
    host, port = addr
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    probe = socket.socket(family, socket.SOCK_STREAM)
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        probe.bind((host, port))
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 10048:
            sys.exit(
                f"Error: Port {port} on {host} is already in use by another running process. "
                f"Stop the conflicting server before starting Skillora AI on {host}:{port}."
            )
    finally:
        probe.close()


def main():
    """Run administrative tasks."""
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    _ensure_runserver_port_available(sys.argv)
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
