import functools
import os
import re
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
    def test_right_click_casts_only_on_the_map_and_keeps_teleport_targets(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            game = (Path(directory) / 'game/com/company/assembleegameclient/game/GameSprite.class.asasm').read_text()
        click = game.split(easy.method('easyRightClick'))[1].split(' end ; trait')[0]
        self.assertRegex(click, r'(?s)"easyTarget"\), 1.*"map_"\)\s+ifeq +(L\d+).*?\1:\s+label\s+getlex .*?"Parameters"\)\s+getproperty .*?"data_"\)\s+getproperty .*?"easyRightCast"\)\s+iffalse +L\d+\s+getlocal2\s+'
                         r'getlocal +5\s+getproperty .*?"mouseX"\)\s+getlocal +5\s+getproperty .*?"mouseY"\)\s+'
                         r'callpropvoid .*?"_-lY"\), 2\s+returnvoid.*"easyTarget"\), 0.*"teleportTo"\), 1')

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_trait_slot_ids_stay_within_trait_counts_for_adobe_flash(self):
        # Adobe Flash rejects the whole ABC (#1107) for a slotid beyond its trait list; Ruffle accepts it.
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            for path in Path(directory).rglob('*.class.asasm'):
                for indent in ['', ' ']:
                    traits = re.findall(rf'(?m)^ {indent}trait .*', path.read_text())
                    ids = [int(i) for t in traits for i in re.findall(r' slotid (\d+)', t)]
                    self.assertLessEqual(max(ids, default=0), len(traits), path.name)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_outline_and_glow_options_each_gate_their_own_apply_filter(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            redrawer = (Path(directory) / 'game/com/company/assembleegameclient/util/TextureRedrawer.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
        glow = redrawer[redrawer.index('"outlineGlow") flag'):]
        glow = glow[:glow.index(' end ; trait')]
        for option, filter_ in [('easyOutlines', 'OUTLINE_FILTER'), ('easyGlow', 'GLOW_FILTER')]:
            gate = rf'"{option}"\)\n +iffalse +(L\d+)\n(?:(?!"easy).)*?"{filter_}"\)\n +callpropvoid +{re.escape(easy.q("applyFilter"))}, 4\n+\1:'
            self.assertRegex(glow, re.compile(gate, re.S))
        self.assertEqual(glow.count('"applyFilter"), 4'), 2)
        self.assertIn('pushstring          "Outlines"', options)
        self.assertIn('pushstring          "Glow"', options)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_chat_input_records_sent_lines_and_recalls_them_with_arrows(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            chat = (Path(directory) / 'game/com/company/assembleegameclient/ui/_-4D.class.asasm').read_text()
        enter = chat[chat.index('trait method QName(PrivateNamespace("*", "com.company.assembleegameclient.ui:_-4D#0"), "_-0-e")'):]
        enter = enter[:enter.index(' end ; trait')]
        self.assertIn('"easyHistoryKey"), 1', enter)
        self.assertRegex(enter, r'"easyRecord"\), 1\n\s+callpropvoid +QName\(PackageNamespace\(""\), "_-Ck"\), 1')
        self.assertRegex(chat, r'(?m)^ trait slot QName\(PackageNamespace\(""\), "easyHistory"\)')
        record = chat[chat.index('trait method QName(PackageNamespace(""), "easyRecord")'):]
        self.assertIn('pushbyte            -20', record[:record.index(' end ; trait')])

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_inventory_hotkeys_equip_and_health_bar_options_draw_bars(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            ui = Path(directory) / 'game/com/company/assembleegameclient/ui'
            inventory = (ui / 'Inventory.class.asasm').read_text()
            hud_bar = (ui / '_-0MY.class.asasm').read_text()
            parameters = (ui.parent / 'parameters/Parameters.class.asasm').read_text()
            objects = (Path(directory) / 'game/com/company/assembleegameclient/objects/GameObject.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
        use = inventory[inventory.index('"useItem")'):]
        self.assertIn('"_-Vq"), 0', use[:use.index(' end ; trait')])
        self.assertNotIn('"attemptUse"), 0', use[:use.index(' end ; trait')])
        self.assertRegex(parameters, r'pushstring +"easyBarNumbers"\s+pushtrue')
        self.assertIn('pushstring          "Bar Numbers"', options)
        self.assertRegex(hud_bar, r'"easyBarNumbers"\)\s+ifne +(L\d+)\s+returnvoid\s+\1:')
        self.assertRegex(hud_bar, r'"_-68"\)\s+getlocal0\s+getproperty .*"parent"\)\s+istype .*"_-TW"\)\s+getlocal0\s+getproperty .*"easyBarNumbers"\)\s+bitand\s+bitor')
        draw = objects[objects.index('"draw") flag OVERRIDE'):]
        draw = re.sub(r'\n\s*\n', '\n', draw[:draw.index(' end ; trait')])
        # Sprites reach the last return; 3D models (towers) return right after their own draw call.
        self.assertRegex(draw, r'callpropvoid .*"easyHealthBar"\), 1\n +returnvoid\n +end ; code')
        self.assertRegex(draw, r'callpropvoid .*"draw"\), 4\n +getlocal0\n +getlocal1\n +callpropvoid .*"easyHealthBar"\), 1\nL\d+:\n(?: +label\n)? +returnvoid')
        bar = objects[objects.index('trait method QName(PackageNamespace(""), "easyHealthBar")'):]
        # Invisible Size-0 helpers (e.g. Abyss LavaTrigger) carry HP but must not get bars.
        self.assertIn('"size_")', bar[:bar.index(' end ; trait')])
        for option, title in [('easyBarsSelf', 'My Health Bar'), ('easyBarsPlayers', 'Player Health Bars'), ('easyBarsEnemies', 'Enemy Health Bars')]:
            self.assertIn(f'"{option}")', objects)
            self.assertIn(f'pushstring          "{title}"', options)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_effects_option_keeps_only_incoming_damage_warnings_and_gates_trails(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            game = Path(directory) / 'game/com/company/assembleegameclient'
            network = (game / 'net/_-1f.class.asasm').read_text()
            projectile = (game / 'objects/Projectile.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
        show = network[network.index('trait method QName(PrivateNamespace("*", "com.company.assembleegameclient.net:_-1f#0"), "_-Vz")'):]
        show = re.sub(r'\n\s*\n', '\n', show[show.index('code\n'):])
        self.assertRegex(show, r'^code\n +getlex .*"Parameters"\)\n +getproperty .*"data_"\)\n +getproperty .*"easyEffects"\)\n +iftrue +(L\d+)\n'
                         r' +pushbyte +4\n +pushbyte +15\n +pushbyte +16\n +newarray +3\n(?:.*\n){4} +ifge +\1\n +returnvoid\n')
        self.assertEqual(projectile.count('"easyTrail"), 3'), 3)
        self.assertIn('pushstring          "Effects"', options)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_flashing_off_keeps_only_bag_and_portal_expiry_flashes(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            game = Path(directory) / 'game/com/company/assembleegameclient'
            objects = (game / 'objects/GameObject.class.asasm').read_text()
            parameters = (game / 'parameters/Parameters.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
        guard = re.sub(r'\n\s*\n', '\n', objects[:objects.index('"apply"), 2')])[-1200:]
        self.assertRegex(guard, r'istype .*"Container"\)\n +iftrue +(L\d+)\n +getlocal0\n +istype .*"Portal"\)\n +iftrue +\1\n +getlex .*"Parameters"\)\n'
                         r' +getproperty .*"data_"\)\n +getproperty .*"easyFlash"\)\n +iftrue +\1\n +pop\n +coerce_a\n +swap\n +pop\n +jump +L\d+\n\1:\n +label\n +callproperty ')
        self.assertRegex(parameters, r'pushstring +"easyFlash"\s+pushtrue')
        tab = options[options.index('"_-RE")\n   method'):]
        self.assertIn('pushstring          "Flashing"', tab[:tab.index(' end ; trait')])

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_enemy_damage_numbers_are_colored_by_the_hp_left_and_armor_piercing_stays_purple(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            game = Path(directory) / 'game/com/company/assembleegameclient'
            objects = (game / 'objects/GameObject.class.asasm').read_text()
            parameters = (game / 'parameters/Parameters.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()

        def method(text, name):
            body = text[text.index(f'"{name}")\n   method'):]
            return re.sub(r'\n\s*\n', '\n', body[:body.index(' end ; trait')])
        self.assertRegex(method(objects, 'damage'), r'pushint +9437439\n +convert_u\n +jump +L\d+\nL\d+:\n +getlocal0\n +getlocal2\n +callproperty .*"easyDamageColor"\), 1\n +convert_u\n')
        self.assertRegex(method(objects, 'easyDamageColor'), r'pushint +16711680\n +setlocal2\n(?:.*\n){2} +getproperty .*"easyDamageColor"\)\n +iffalse +(L\d+)\n(?:.*\n){2} +getproperty .*"isEnemy_"\)\n +iffalse +\1\n'
                         r'(?:.*\n){3} +getproperty .*"_-aY"\)\n +getlocal1\n +subtract\n +callproperty .*"max"\), 2\n(?:.*\n)+? +getproperty .*"_-LT"\)\n +divide\n(?:.*\n)+\1:\n(?: +label\n)? +getlocal2\n +returnvalue')
        self.assertRegex(parameters, r'pushstring +"easyDamageColor"\s+pushtrue')
        self.assertIn('pushstring          "Damage Colours"', method(options, '_-RE'))

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_frame_rate_option_sets_stage_frame_rate_each_game_frame_and_fits_options(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            game = (Path(directory) / 'game/com/company/assembleegameclient/game/GameSprite.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()
            idle = (Path(directory) / 'game/com/company/assembleegameclient/game/_-0H-.class.asasm').read_text()
            player = (Path(directory) / 'game/com/company/assembleegameclient/objects/Player.class.asasm').read_text()
        frame = game[game.index('GameSprite/instance"), "onEnterFrame")\n   method'):]
        frame = re.sub(r'\n\s*\n', '\n', frame[frame.index('code\n'):frame.index(' end ; trait')])
        self.assertRegex(frame, r'^code\n +getlocal0\n +getproperty .*"stage"\)\n +getproperty .*"frameRate"\)\n(?:.*\n){2} +getproperty .*"easyFrameRate"\)\n'
                         r' +ifeq +(L\d+)\n(?:.*\n){4} +getproperty .*"easyFrameRate"\)\n +setproperty .*"frameRate"\)\n\1:')
        tab = options[options.index('"_-RE")\n   method'):]
        tab = tab[:tab.index(' end ; trait')]
        self.assertIn('pushstring          "Frame Rate"', tab)
        for verb in ('addEventListener', 'removeEventListener'):
            self.assertRegex(idle, r'"MOUSE_DOWN"\)\n +getlocal0\n +getproperty .*"onMouseMove"\)\n +callpropvoid .*"' + verb + r'"\), 2')
        shoot = player[player.index('"_-GY")\n   method'):]
        self.assertRegex(shoot[:shoot.index(' end ; trait')], r'code\n +getlocal0\n +getproperty .*"map_"\)\n +getproperty .*"gs_"\)\n +getproperty .*"_-0HR"\)\n +pushbyte +0\n +setproperty .*"_-78"\)')
        self.assertIn('pushstring          "Minimap Bags"', tab)
        controls_tab = options[options.index('"_-q9")\n   method'):]
        controls_tab = controls_tab[:controls_tab.index(' end ; trait')]
        # Input options sit after the native Controls rows, not on Graphics.
        self.assertRegex(controls_tab, r'(?s)"Double Click for Gold".*"Right-Click Ability".*"Bag Swap".*"Mundane Guard".*"Thirsty Guard".*"Teleport Guard".*returnvoid')
        for title in ['Right-Click Ability', 'Bag Swap', 'Fame Guard']:
            self.assertNotIn(f'pushstring          "{title}"', tab)
        layout = options[options.index('"_-yZ")\n   method'):]
        spacing = int(re.search(r'pushbyte +(\d+)\n+ +multiply\n+ +pushbyte +122\n', layout)[1])
        self.assertGreaterEqual(spacing, 32)
        # Two columns of 32px controls from y=122 must not overlap and must end above the bottom buttons at y=520; the Fullscreen row exists only in AIR ("Desktop"), never in Ruffle or Flash Player.
        for page in [tab, controls_tab]:
            controls = page.count('"_-yZ"), 1') - ('pushstring          "Desktop"' in page)
            self.assertLessEqual(122 + (controls - 1) // 2 * spacing + 32, 520)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_wasted_potions_are_refused_and_bag_swap_option_gates_full_inventory_swap(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            slot = (Path(directory) / 'game/com/company/assembleegameclient/ui/_-E6.class.asasm').read_text()
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()

        def method(name):
            body = slot[slot.index(f'"{name}")\n   method'):]
            return re.sub(r'\n\s*\n', '\n', body[:body.index(' end ; trait')])
        self.assertRegex(method('attemptUse'), r'code\n +getlocal0\n +callproperty .*"easyWasted"\), 0\n +iffalse +(L\d+)\n +getlex .*"_-5T"\)\n +pushstring +"error"\n(?:.*\n){2}\1:')
        wasted = method('easyWasted')
        for marker in ['"Consumable"', '"Activate")', '"Heal"', '"HealNova"', '"Magic"', '"MagicNova"', '"_-q-")', '"_-IT")', '"_-aY")', '"_-LT")', '"_-86")', '"_-a7")']:
            self.assertIn(marker, wasted)
        self.assertIn('"easyBagSwap"), 1', method('_-00W'))
        self.assertNotIn('"_-0Av"), 1', method('_-00W'))
        self.assertIn('"_-0Av"), 1', method('_-Vq'))
        self.assertRegex(method('easyBagSwap'), r'"easyBagSwap"\)\n +iftrue +(L\d+)\n +getlex .*"_-5T"\)\n +pushstring +"error"\n(?:.*\n){2}\1:\n(?:.*\n){3} +callpropvoid .*"_-0Av"\), 1')
        self.assertIn('pushstring          "Bag Swap"', options)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_fame_guards_refuse_abilities_own_inventory_potions_and_teleports(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            files = {name: (Path(directory) / 'game/com/company/assembleegameclient' / name).read_text()
                     for name in ['ui/_-E6.class.asasm', 'objects/Player.class.asasm', 'net/_-1f.class.asasm', 'parameters/Parameters.class.asasm']}
            options = (Path(directory) / 'game/_-0CP/Options.class.asasm').read_text()

        def method(file, name):
            body = files[file][files[file].index(f'"{name}")\n   method'):]
            return re.sub(r'\n\s*\n', '\n', body[:body.index(' end ; trait')])
        sound = r'\n +getlex .*"_-5T"\)\n +pushstring +"error"\n +callpropvoid .*"play"\), 1\n'
        refuse = r'\n +iffalse +(L\d+)' + sound + r' +returnvoid\n\1:'
        guard = lambda name: r'"data_"\)\n +getproperty .*"' + name + r'"\)'
        self.assertRegex(method('objects/Player.class.asasm', '_-lY'), r'code\n +getlex .*"Parameters"\)\n +getproperty .*' + guard('easyMundaneGuard') + refuse)
        self.assertRegex(method('objects/Player.class.asasm', 'teleportTo'), r'code\n.*\n +getproperty .*' + guard('easyTeleportGuard') + r'\n +iffalse +(L\d+)' + sound + r' +pushfalse\n +returnvalue\n\1:')
        self.assertRegex(method('net/_-1f.class.asasm', '_-Ck'), r'code\n.*\n +getproperty .*' + guard('easyTeleportGuard') + r'\n +iffalse +(L\d+)\n +getlocal1\n +callproperty .*"toLowerCase"\), 0\n +pushstring +"\^.*/teleport.*"\n +callproperty .*"search"\), 1\n +pushbyte +0\n +ifne +\1' + sound + r' +returnvoid\n\1:')
        self.assertRegex(method('ui/_-E6.class.asasm', 'attemptUse'), r'"easyWasted"\), 0\n(?:.*\n){5}L\d+:\n +label\n +getlocal0\n +callproperty .*"easyThirsty"\), 0' + refuse)
        thirsty = method('ui/_-E6.class.asasm', 'easyThirsty')
        self.assertRegex(thirsty, guard('easyThirstyGuard') + r'\n +iffalse +(L\d+)\n(?:.*\n)+? +pushstring +"Potion"\n +callproperty .*"hasOwnProperty"\), 1\n +iffalse +\1\n'
                         r'(?:.*\n){2} +getproperty .*"_-iA"\)\n(?:.*\n){4} +getproperty .*"player_"\)\n +ifne +\1\n +pushtrue\n +returnvalue\n\1:\n(?:.*\n)*? +pushfalse\n +returnvalue')
        defaults = re.sub(r'\n\s*\n', '\n', files['parameters/Parameters.class.asasm'])
        for name, bit in [('easyMundaneGuard', 1), ('easyThirstyGuard', 2)]:
            self.assertRegex(defaults, rf'pushstring +"{name}"\n.*\n +getproperty .*"data_"\)\n +getproperty .*"easyFameGuard"\)\n +pushbyte +{bit}\n +bitand\n +convert_b\n')
        self.assertRegex(defaults, r'pushstring +"easyTeleportGuard"\n +pushfalse\n')
        tab = options[options.index('"_-q9")\n   method'):]
        tab = tab[:tab.index(' end ; trait')]
        for title in ['Mundane Guard', 'Thirsty Guard', 'Teleport Guard']:
            self.assertEqual(tab.count(f'pushstring          "{title}"'), 1)

    @unittest.skipUnless(os.environ.get('RABCDASM'), 'Set RABCDASM for native assembly tests')
    def test_minimap_draws_bags_by_rarity_under_the_player_arrow(self):
        abc = [data for tag, _, data in easy.tags(easy_movie()) if tag == 82][1]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'game.abc').write_bytes(abc[abc.index(0, 4) + 1:])
            subprocess.run([str(Path(os.environ['RABCDASM']).resolve() / 'rabcdasm'), str(Path(directory) / 'game.abc')], check=True)
            minimap = (Path(directory) / 'game/com/company/assembleegameclient/ui/_-ej.class.asasm').read_text()
            parameters = (Path(directory) / 'game/com/company/assembleegameclient/parameters/Parameters.class.asasm').read_text()
        draw = minimap[minimap.index('trait method QName(PackageNamespace(""), "draw")'):]
        draw = draw[:draw.index(' end ; trait')]
        self.assertRegex(draw, r'getlocal +7\n +callpropvoid .*"easyBags"\), 1\n(?:.*\n)+? +callpropvoid .*"beginBitmapFill"\), 3\n(?:.*\n)+? +returnvoid')
        bags = minimap[minimap.index('trait method QName(PackageNamespace(""), "easyBags")'):]
        bags = re.sub(r'\n\s*\n', '\n', bags[:bags.index(' end ; trait')])
        self.assertRegex(bags, r'"easyMinimapBags"\)\n +convert_i\n +setlocal2\n +pushshort +1280\n +pushshort +1283\n +pushshort +1287\n +pushshort +1288\n +pushshort +1289\n')
        self.assertRegex(bags, r'"texture_"\)(?:.*\n)+? +callpropvoid .*"beginBitmapFill"\), 3')
        for memory in ['easyBagMap', 'easyBagZones', 'easyBagSeen', 'easyBagObjects', 'easyBagTextures']:
            self.assertRegex(minimap, rf'\n trait slot QName\(PackageNamespace\(""\), "{memory}"\) type ')
        # Each map name keeps its own memory, so a Realm's bags survive a trip to the Nexus and back.
        self.assertRegex(bags, r'"easyBagMap"\)\n +getlocal0\n +getproperty .*"map_"\)\n +getproperty .*"name_"\)\n +ifstricteq +\w+\n +getlex .*\n +getproperty .*"easyBagZones"\)\n(?:.*\n){8} +newarray +3\n +setproperty .*\n(?:.*\n)+? +setproperty .*"easyBagSeen"\)\n(?:.*\n)+? +setproperty .*"easyBagObjects"\)')
        self.assertRegex(bags, r'"goDict_"\)\n(?:.*\n)+? +iftrue +\w+\n(?:.*\n)+? +subtract\n +pushint +60000\n +ifgt +\w+\n(?:.*\n)+? +pushshort +324\n +iflt ')
        self.assertRegex(parameters, r'pushstring +"easyMinimapBags"\s+pushbyte +0\s')
