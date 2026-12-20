import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('qtime_https', ROOT/'bin/host/qtime_https.py')
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)


class HttpsTests(unittest.TestCase):
    def setUp(self):
        self.network = dict(nwid='1234567890abcdef', status='OK',
                            assignedAddresses=['fd00::1/64', '10.121.15.193/16'])

    def test_selects_single_network_and_rejects_bad_addresses(self):
        self.assertEqual(proxy.detect([self.network], '10.121.2.1'),
                         ('1234567890abcdef', '10.121.15.193'))
        for peer in ('127.0.0.1', '10.121.15.193', '8.8.8.8', '10.121.2.1/16', '10.122.0.4'):
            with self.assertRaises(ValueError):
                proxy.detect([self.network], peer)
        for networks in ([], [dict(self.network,status='ACCESS_DENIED')],
                         [self.network, dict(self.network,nwid='aaaaaaaaaaaaaaaa')]):
            with self.assertRaises(ValueError):
                proxy.detect(networks,'10.121.2.1')

    def test_only_overlay_is_published_and_only_webapp_is_targeted(self):
        caddy, spec = proxy.files('10.121.15.193', '10.121.2.1', 'local_net')
        self.assertIn('not remote_ip 10.121.2.1', caddy)
        self.assertIn('reverse_proxy webapp:80', caddy)
        data = json.loads(spec)
        self.assertEqual(list(data['services']), ['gateway'])
        self.assertEqual(data['services']['gateway']['ports'], ['10.121.15.193:8443:8443/tcp'])
        self.assertNotIn('docker.sock', spec)

    def test_refresh_without_opt_in_is_inert(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(proxy,'ROOT',Path(temp)), \
                patch.object(proxy.os,'geteuid',return_value=0), patch.object(proxy.os,'umask'), \
                patch.object(proxy.sys,'argv',['qtime_https.py','refresh']), patch.object(proxy,'run') as run:
            proxy.main()
            run.assert_not_called()

    def test_multiple_docker_networks_fail_closed(self):
        with patch.object(proxy,'run',return_value='{"net1":{},"net2":{}}'):
            with self.assertRaises(ValueError):
                proxy.app_network()
