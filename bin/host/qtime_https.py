#!/usr/bin/env python3
"""Opt-in Q-Time HTTPS gateway. All state belongs to this independent Compose project."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path('/var/lib/qtime-https')
CERT = ROOT / 'data/caddy/pki/authorities/local/root.crt'
PROJECT = 'timetracking-tls'
IMAGE = 'caddy:2-alpine'


def run(*args, timeout=30):
    return subprocess.run(args, text=True, capture_output=True, check=True, timeout=timeout).stdout


def ipv4(value):
    addr = ipaddress.IPv4Address(value)
    if not addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
        raise ValueError('Gebruik een privé-IPv4-adres op ZeroTier.')
    return addr


def detect(networks, central, selected=None):
    peer = ipv4(central)
    matches = set()
    for network in networks:
        nwid = str(network.get('nwid') or network.get('id') or '').lower()
        if not re.fullmatch('[0-9a-f]{16}', nwid) or network.get('status') != 'OK':
            continue
        if selected and selected != nwid:
            continue
        for cidr in network.get('assignedAddresses') or []:
            try:
                interface = ipaddress.IPv4Interface(cidr)
                ipv4(interface.ip)
            except ValueError:
                continue
            if (peer in interface.network and peer != interface.ip and
                    (interface.network.prefixlen >= 31 or peer not in
                     (interface.network.network_address, interface.network.broadcast_address))):
                matches.add((nwid, str(interface.ip)))
    if len(matches) != 1:
        raise ValueError('Geen eenduidig actief ZeroTier-netwerk voor Q-Central. Controleer het bronadres en --network.')
    return matches.pop()


def app_network():
    raw = run('docker', 'inspect', '--format', '{{json .NetworkSettings.Networks}}', 'webapp')
    networks = json.loads(raw)
    if len(networks) != 1:
        raise ValueError('De webapp moet op precies één Docker-netwerk actief zijn.')
    name = next(iter(networks))
    if name in ('host', 'bridge', 'none') or not re.fullmatch(r'[a-zA-Z0-9_.-]+', name):
        raise ValueError('Geen geschikt Docker-netwerk voor Q-Time.')
    run('docker', 'exec', 'webapp', 'test', '-f', '/usr/share/nginx/html/version.json')
    return name


def files(address, peer, network):
    address, peer = str(ipv4(address)), str(ipv4(peer))
    config = f"""{{
    admin off
    auto_https disable_redirects
    default_sni {address}
    skip_install_trust
    servers {{
        protocols h1 h2
    }}
}}
https://{address}:8443 {{
    tls internal
    @blocked not remote_ip {peer}
    respond @blocked 403
    reverse_proxy webapp:80
}}
"""
    compose = {
        'services': {'gateway': {
            'image': IMAGE, 'restart': 'unless-stopped',
            'ports': [address + ':8443:8443/tcp'],
            'networks': ['app'],
            'volumes': ['./Caddyfile:/etc/caddy/Caddyfile:ro', './data:/data', './config:/config'],
            'security_opt': ['no-new-privileges:true'],
            'cap_drop': ['ALL'], 'cap_add': ['NET_BIND_SERVICE'],
        }},
        'networks': {'app': {'external': True, 'name': network}},
    }
    return config, json.dumps(compose, indent=2)


def save(name, value):
    target = ROOT / name
    temp = ROOT / (name + '.new')
    temp.write_text(value, encoding='utf-8')
    temp.replace(target)


def compose(*args):
    return run('docker', 'compose', '-p', PROJECT, '-f', str(ROOT/'compose.json'), *args, timeout=240)


def apply(peer, selected):
    networks = json.loads(run('zerotier-cli', '-j', 'listnetworks'))
    nwid, addr = detect(networks, peer, selected)
    config, spec = files(addr, peer, app_network())
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    ROOT.chmod(0o700)
    for name in ('data', 'config'):
        (ROOT/name).mkdir(mode=0o700, exist_ok=True)
    if (ROOT / 'enabled.json').is_file() and not CERT.is_file():
        raise ValueError('Bestaande CA ontbreekt. Herstel de gatewaydata voordat je opnieuw activeert.')
    save('Caddyfile', config)
    save('compose.json', spec)
    compose('config', '--quiet')
    # A bind-mounted file can be replaced without Docker noticing the inode change.
    compose('up', '-d', '--force-recreate', 'gateway')
    for _ in range(30):
        if CERT.is_file() and compose('ps', '--status', 'running', '--services').strip() == 'gateway':
            save('enabled.json', json.dumps({'central': str(peer), 'network': nwid}))
            print(f'<OK> Q-Time HTTPS https://{addr}:8443 voor Q-Central {peer}. Controleer via de portal.')
            print('Publiek CA-certificaat: ' + str(CERT))
            return
        time.sleep(1)
    raise RuntimeError('Geen actieve gateway met CA-certificaat. Controleer de gatewaylog.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    enable = commands.add_parser('enable')
    enable.add_argument('central', help='ZeroTier IPv4-bronadres van Q-Central')
    enable.add_argument('--network', help='ZeroTier-netwerk-ID indien meer dan één netwerk actief is')
    for op in ('refresh', 'disable', 'status', 'ca'):
        commands.add_parser(op)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error('Voer uit als root.')
    os.umask(0o077)
    enabled = ROOT / 'enabled.json'
    if args.operation == 'enable':
        apply(str(ipv4(args.central)), args.network)
    elif args.operation == 'refresh':
        if enabled.is_file():
            cfg = json.loads(enabled.read_text())
            apply(cfg['central'], cfg['network'])
    elif args.operation == 'disable':
        if (ROOT / 'compose.json').is_file():
            compose('down')
        if enabled.exists():
            enabled.unlink()
        print('HTTPS gestopt. CA en bestaande Q-Time-containers blijven behouden.')
    elif args.operation == 'ca':
        print(CERT.read_text().strip())
    elif args.operation == 'status':
        print(compose('ps') if (ROOT/'compose.json').is_file() else 'HTTPS is nog niet ingesteld.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print('<ERROR> Q-Time HTTPS: ' + str(exc), file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr[-800:], file=sys.stderr)
        raise SystemExit(1)
