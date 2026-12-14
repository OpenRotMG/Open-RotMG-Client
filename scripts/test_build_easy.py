import functools
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import build_easy as easy

ROOT = Path(__file__).resolve().parents[1]


@functools.cache
def easy_movie():
    return easy.build(Path(os.environ['RABCDASM']).resolve(), (ROOT / 'web/client.swf').read_bytes())


class EasyClientTest(unittest.TestCase):
    def test_missing_anchor_fails_instead_of_shipping_a_partial_client(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Parameters.class.asasm'
            path.write_text('  trait method QName(PackageNamespace(""), "load")\n   code\n  end ; trait\n')
            with self.assertRaisesRegex(RuntimeError, 'Easy Client anchor'):
                easy.edit(path, 'trait method QName(PackageNamespace(""), "load")', '"AssembleeGameClientOptions"', '"x"')

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_reference_movie_gains_easy_options_platform_and_teleport_input(self):
        movie = easy_movie()
        self.assertEqual((movie[:3], struct.unpack_from('<I', movie, 4)[0]), (b'FWS', len(movie)))
        for marker in [b'OpenRotMGEasyClientOptions', b'openrotmg-easy', b'easyRightClick', b'[/realm]', b'easyParticles', b'easyEffect']:
            self.assertIn(marker, movie)
        self.assertNotIn(b'AssembleeGameClientOptions', movie)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_outlines_option_gates_the_texture_glow_pass(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            redrawer = (Path(directory) / 'game/com/company/assembleegameclient/util/TextureRedrawer.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
        glow = redrawer[redrawer.index('"outlineGlow") flag'):]
        self.assertIn('"easyOutlines")\n     iftrue', glow[:glow.index('pushfalse')])
        self.assertIn('pushstring          "Outlines"', options)
