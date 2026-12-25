"""Derive the Easy Client from a server-patched 123.5.1 movie.

Usage: python3 scripts/build_easy.py /path/to/RABCDAsm INPUT.swf OUTPUT.swf
Disassembles the game ABC, applies the Easy Client method edits and writes an uncompressed movie.
"""
import argparse
import re
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

from build_spectator import q, private, instructions, add_method, OBJECTS, PARAMETERS

UI = 'com.company.assembleegameclient.ui'
INDEX = 'MultinameL([PackageNamespace("")])'
PLATFORM = 'openrotmg-easy'
DATA = f'getlex {q("Parameters", PARAMETERS)}\ngetproperty {q("data_")}'
PUSH = 'QName(Namespace("http://adobe.com/AS3/2006/builtin"), "push")'


def edit(path, method, old, new):
    text = path.read_text()
    if text.count(method) != 1:
        raise RuntimeError(f'Expected one {method} in {path.name}')
    start = text.index(method)
    indent = re.match(r' *', text[text.rfind('\n', 0, start) + 1:]).group()
    end = text.index('\n' + indent + 'end ; ', start)
    body = text[start:end]
    if body.count(old) != 1:
        raise RuntimeError(f'Expected one Easy Client anchor in {path.name} {method}: {old!r}')
    # Inserted code can need more operand stack than the original method.
    body = re.sub(r'maxstack (\d+)', lambda m: f'maxstack {max(int(m[1]), 24)}', body.replace(old, new), count=1)
    path.write_text(text[:start] + body + text[end:])


def prefix(path, method, code):
    text = path.read_text()
    start = text.index(method)
    code_line = re.compile(r'(?m)^ +code\n').search(text, start)
    stack = re.compile(r'maxstack \d+').search(text, start)
    text = text[:code_line.end()] + instructions(code) + text[code_line.end():]
    path.write_text(text[:stack.start()] + f'maxstack {max(int(stack[0].split()[1]), 24)}' + text[stack.end():])


def method(name, ns=q):
    return f'trait method {ns(name)}'


def static_slot(path, name, type_):
    text = path.read_text()
    if text.count('\nend ; class') != 1:
        raise RuntimeError(f'Expected one class in {path}')
    path.write_text(text.replace('\nend ; class', f'\n trait slot {q(name)} type {type_} end\nend ; class'))


def slot(path, name, type_, value):
    text = path.read_text()
    path.write_text(text.replace(' end ; instance', f'  trait slot {q(name)} type {type_} value {value} end\n end ; instance', 1))


def choice(name, title, description, labels, values):
    code = f'''getlocal0
    findpropstrict {q('_-0Ij', '_-0CP')}
    pushstring "{name}"
    getlex {q('Vector', '__AS3__.vec')}
    getlex {q('String')}
    applytype 1
    pushbyte {len(labels)}
    construct 1\n'''
    for index, label in enumerate(labels):
        code += f'dup\npushbyte {index}\npushstring "{label}"\nsetproperty {INDEX}\n'
    code += ''.join(values) + f'''newarray {len(values)}
    pushstring "{title}"
    pushstring "{description}"
    pushnull
    constructprop {q('_-0Ij', '_-0CP')}, 6
    callpropvoid {private('_-yZ', '_-0CP:Options#0')}, 1\n'''
    return code


def transform(root):
    parameters = root / 'com/company/assembleegameclient/parameters/Parameters.class.asasm'
    camera = root / 'com/company/assembleegameclient/map/_-0Dv.class.asasm'
    world = root / 'com/company/assembleegameclient/map/_-Xl.class.asasm'
    objects = root / 'com/company/assembleegameclient/objects/GameObject.class.asasm'
    player = root / 'com/company/assembleegameclient/objects/Player.class.asasm'
    projectile = root / 'com/company/assembleegameclient/objects/Projectile.class.asasm'
    redrawer = root / 'com/company/assembleegameclient/util/TextureRedrawer.class.asasm'
    network = root / 'com/company/assembleegameclient/net/_-1f.class.asasm'
    game = root / 'com/company/assembleegameclient/game/GameSprite.class.asasm'
    idle = root / 'com/company/assembleegameclient/game/_-0H-.class.asasm'
    chat = root / 'com/company/assembleegameclient/ui/_-4D.class.asasm'
    minimap = root / 'com/company/assembleegameclient/ui/_-ej.class.asasm'
    inventory = root / 'com/company/assembleegameclient/ui/Inventory.class.asasm'
    slot_ = root / 'com/company/assembleegameclient/ui/_-E6.class.asasm'
    hud_bar = root / 'com/company/assembleegameclient/ui/_-0MY.class.asasm'
    options = root / '_-0CP/Options.class.asasm'
    player_type = q('Player', OBJECTS)
    mouse = q('MouseEvent', 'flash.events')
    key = lambda name: f'getlex              {q("_-HV", "com.company.util")}\n     getproperty         {q(name)}'

    # A separate options store keeps Easy defaults from rewriting Classic players' saved settings.
    edit(parameters, method('load'), '"AssembleeGameClientOptions"', '"OpenRotMGEasyClientOptions"')
    defaults = method('_-fX')
    for name, old, new in [('escapeToNexus', '_-SS', 'R'), ('escapeToNexus2', 'F5', '_-SS'), ('resetToDefaultCameraAngle', 'R', 'Z')]:
        edit(parameters, defaults, f'pushstring          "{name}"\n     {key(old)}', f'pushstring          "{name}"\n     {key(new)}')
    edit(parameters, defaults, 'pushstring          "allowRotation"\n     pushfalse', 'pushstring          "allowRotation"\n     pushtrue')
    for name in ['cameraAngle', 'defaultCameraAngle']:
        edit(parameters, defaults, f'pushstring          "{name}"\n     pushbyte            7', f'pushstring          "{name}"\n     pushbyte            0')
    default = lambda name, value: f'getlocal0\npushstring "{name}"\n{value}\ncallpropvoid {private("_-iw", PARAMETERS + ":Parameters/class#0")}, 2\n'
    prefix(parameters, defaults, default('easyZoom', 'pushshort 150') + default('easyOthers', 'pushbyte 100')
           + default('easyAllyShots', 'pushtrue') + default('easyOutlines', 'pushtrue')
           + default('easyGlow', 'pushtrue') + default('easyParticles', 'pushtrue') + default('easyEffects', 'pushtrue')
           + default('easyBarNumbers', 'pushtrue') + default('easyBarsSelf', 'pushfalse')
           + default('easyBarsPlayers', 'pushfalse') + default('easyBarsEnemies', 'pushfalse')
           + default('easyFrameRate', 'pushbyte 60') + default('easyBagSwap', 'pushtrue')
           + default('easyRightCast', 'pushtrue') + default('easyMinimapBags', 'pushbyte 0')
           # The first Fame Guard was one option: bit 1 kept Mundane and bit 2 kept Thirsty. Its players must not lose a guard.
           + ''.join(default(name, f'{DATA}\ngetproperty {q("easyFameGuard")}\npushbyte {bit}\nbitand\nconvert_b')
                     for name, bit in [('easyMundaneGuard', 1), ('easyThirstyGuard', 2)])
           + default('easyTeleportGuard', 'pushfalse') + default('easyFlash', 'pushtrue')
           + default('easyDamageColor', 'pushtrue'))
    edit(parameters, ' cinit\n', '"[/tutorial]: enter the tutorial\\n"',
         '"[/tutorial]: enter the tutorial\\n[/vault]: go to your vault\\n[/realm]: go to the most populated realm\\n"')

    # Only the gameplay camera zooms; title and other scenes keep their own cameras at 1.
    slot(camera, 'easyZoom', q('Number'), 'Integer(1)')
    scaled = ''.join(f'getlocal2\ngetproperty {q(side)}\ngetlocal0\ngetproperty {q("easyZoom")}\nmultiply\n' for side in ['x', 'y', 'width', 'height'])
    edit(camera, method('_-Kg'), '      getlocal2\n      pushfalse\n      callpropvoid        QName(PackageNamespace(""), "_-K"), 6',
         instructions(f'''getlocal0
         {DATA}
         getproperty {q('easyZoom')}
         pushbyte 100
         divide
         setproperty {q('easyZoom')}
         findpropstrict {q('Rectangle', 'flash.geom')}
         {scaled}
         constructprop {q('Rectangle', 'flash.geom')}, 4
         pushfalse''') + '      callpropvoid        QName(PackageNamespace(""), "_-K"), 6')
    zoom = f'getlocal1\ngetproperty {q("easyZoom")}'
    for axis in ['x', 'y']:
        edit(world, method('draw'), f'getproperty         {q(axis)}\n      negate\n      initproperty        {q(axis)}',
             f'getproperty         {q(axis)}\n      negate\n' + instructions(f'{zoom}\ndivide') + f'      initproperty        {q(axis)}')
    edit(world, method('draw'), f'initproperty        {q("y")}\n', f'initproperty        {q("y")}\n' + instructions(
        ''.join(f'getlocal0\npushbyte 1\n{zoom}\ndivide\nsetproperty {q(scale)}\n' for scale in ['scaleX', 'scaleY'])))

    # Ally shots and hit particles are presentation only: the server never consults their client-side hits.
    edit(network, method('_-PF', lambda n: private(n, 'com.company.assembleegameclient.net:_-1f#0')),
         f'callpropvoid        {q("addObj")}, 3', f'callpropvoid        {q("easyAllyShot")}, 3')
    for path, count in [(objects, 3), (projectile, 2)]:
        text, found = re.subn(r'("(?:Hit|Explosion)Effect"\), \d\n(?: +get\w+ +.*\n)+ +callpropvoid +)' + re.escape(q('addObj')), r'\1' + q('easyEffect'), path.read_text())
        if found != count:
            raise RuntimeError(f'Expected {count} hit effects in {path.name}, found {found}')
        path.write_text(text)
    text, found = re.subn(r'("_-06s"\), 6\n(?: +get\w+ +.*\n)+ +callpropvoid +)' + re.escape(q('addObj')), r'\1' + q('easyTrail'), projectile.read_text())
    if found != 3:
        raise RuntimeError(f'Expected 3 projectile trail particles, found {found}')
    projectile.write_text(text)
    # Effects Off keeps only server effects warning of incoming enemy damage: Throw (4), Flash (15) and ThrowProjectile (16).
    prefix(network, method('_-Vz', lambda n: private(n, 'com.company.assembleegameclient.net:_-1f#0')), f'''{DATA}
    getproperty {q('easyEffects')}
    iftrue shown
    pushbyte 4
    pushbyte 15
    pushbyte 16
    newarray 3
    getlocal1
    getproperty {q('effectType_')}
    callproperty {q('indexOf')}, 1
    pushbyte 0
    ifge shown
    returnvoid
    shown:''')
    for name, option in [('easyAllyShot', 'easyAllyShots'), ('easyEffect', 'easyParticles'), ('easyTrail', 'easyEffects')]:
        add_method(world, name, [q('BasicObject', OBJECTS), q('Number'), q('Number')], f'''getlocal0
        pushscope
        {DATA}
        getproperty {q(option)}
        iffalse done
        getlocal0
        getlocal1
        getlocal2
        getlocal3
        callpropvoid {q('addObj')}, 3
        done:
        returnvoid''', locals_=4)

    # The GlowFilter passes dominate combat redraws; each Off option jumps over its own applyFilter.
    for option, start, filter_ in [('easyOutlines', 'L88:\n     iftrue              L124\n', 'OUTLINE_FILTER'), ('easyGlow', 'L116:\n', 'GLOW_FILTER')]:
        edit(redrawer, method('outlineGlow'), start, start + instructions(f'{DATA}\ngetproperty {q(option)}\niffalse {option}Off'))
        apply = f'"{filter_}")\n     callpropvoid        {q("applyFilter")}, 4\n'
        edit(redrawer, method('outlineGlow'), apply, apply + instructions(f'{option}Off:'))

    # Every object shares one Graphics, so per-player opacity uses faded copies of its textures.
    static_slot(objects, 'easyFades', q('Dictionary', 'flash.utils'))
    static_slot(objects, 'easyFadeAlpha', q('Number'))
    add_method(objects, 'easyAlpha', [], f'''getlocal0
    pushscope
    getlocal0
    istype {player_type}
    iffalse opaque
    getlocal0
    getproperty {q('map_')}
    getproperty {q('player_')}
    getlocal0
    ifstricteq opaque
    {DATA}
    getproperty {q('easyOthers')}
    pushbyte 100
    divide
    returnvalue
    opaque:
    pushbyte 1
    returnvalue''', returns=q('Number'))
    fades = f'getlex {q("GameObject", OBJECTS)}\ngetproperty {q("easyFades")}'
    add_method(objects, 'easyFade', [q('BitmapData', 'flash.display')], f'''getlocal0
    pushscope
    getlocal0
    callproperty {q('easyAlpha')}, 0
    setlocal2
    getlocal2
    pushbyte 1
    ifge keep
    getlocal1
    iffalse keep
    getlex {q('GameObject', OBJECTS)}
    getproperty {q('easyFadeAlpha')}
    getlocal2
    ifeq cached
    getlex {q('GameObject', OBJECTS)}
    findpropstrict {q('Dictionary', 'flash.utils')}
    pushtrue
    constructprop {q('Dictionary', 'flash.utils')}, 1
    setproperty {q('easyFades')}
    getlex {q('GameObject', OBJECTS)}
    getlocal2
    setproperty {q('easyFadeAlpha')}
    cached:
    {fades}
    getlocal1
    getproperty {INDEX}
    coerce {q('BitmapData', 'flash.display')}
    setlocal3
    getlocal3
    iftrue done
    getlocal1
    callproperty {q('clone')}, 0
    coerce {q('BitmapData', 'flash.display')}
    setlocal3
    getlocal3
    getlocal3
    getproperty {q('rect')}
    findpropstrict {q('ColorTransform', 'flash.geom')}
    pushbyte 1
    pushbyte 1
    pushbyte 1
    getlocal2
    constructprop {q('ColorTransform', 'flash.geom')}, 4
    callpropvoid {q('colorTransform')}, 2
    {fades}
    getlocal1
    getlocal3
    setproperty {INDEX}
    done:
    getlocal3
    returnvalue
    keep:
    getlocal1
    returnvalue''', locals_=4, returns=q('BitmapData', 'flash.display'))
    texture = f'callproperty        QName(ProtectedNamespace("_-iP"), "getTexture"), 2\n      coerce              {q("BitmapData", "flash.display")}\n      setlocal            4\n'
    edit(objects, method('draw'), texture, texture + instructions(f'getlocal0\ngetlocal 4\ncallproperty {q("easyFade")}, 1\ncoerce {q("BitmapData", "flash.display")}\nsetlocal 4'))
    name = f'getproperty         {q("_-Ug")}\n      setproperty         {q("bitmapData")}'
    edit(objects, method('_-oL'), name, f'getproperty         {q("_-Ug")}\n' + instructions(f'getlocal0\nswap\ncallproperty {q("easyFade")}, 1') + f'      setproperty         {q("bitmapData")}')
    # A flash retints the sprite a little differently every frame, so each frame misses the texture caches; Off keeps only the bag and portal expiry warnings.
    apply = f'callproperty        {q("apply")}, 2\n'
    edit(objects, method('getTexture', lambda name: f'QName(ProtectedNamespace("_-iP"), "{name}")'), apply, instructions(f'''getlocal0
    istype {q('Container', OBJECTS)}
    iftrue easyFlash
    getlocal0
    istype {q('Portal', OBJECTS)}
    iftrue easyFlash
    {DATA}
    getproperty {q('easyFlash')}
    iftrue easyFlash
    pop
    coerce_a
    swap
    pop
    jump easyUnflashed
    easyFlash:
    callproperty {q('apply')}, 2
    easyUnflashed:'''))
    hidden = f'getlocal0\ncallproperty {q("easyAlpha")}, 0\npushbyte 0\nifgt visible\nreturnvoid\nvisible:'
    prefix(player, method('draw'), hidden)
    prefix(objects, method('drawShadow'), hidden)

    # Inventory hotkeys take the slot double-click path (_-Vq), which equips gear and otherwise uses the item.
    edit(inventory, method('useItem'), f'callpropvoid        {q("attemptUse")}, 0', instructions(f'''dup
    getproperty {q('_-XB')}
    iffalse empty
    callpropvoid {private('_-Vq', UI + ':_-E6')}, 0
    returnvoid
    empty:
    pop'''))

    # attemptUse is the only consumable path (double-click, hotkeys, bags); Heal/Magic-only items are refused when nothing would be restored.
    error_sound = f'getlex {q("_-5T", "_-vf")}\npushstring "error"\ncallpropvoid {q("play")}, 1'
    prefix(slot_, method('attemptUse'), f'getlocal0\ncallproperty {q("easyWasted")}, 0\niffalse easyUse\n{error_sound}\nreturnvoid\neasyUse:\n'
           f'getlocal0\ncallproperty {q("easyThirsty")}, 0\niffalse easyDrink\n{error_sound}\nreturnvoid\neasyDrink:')
    guard = lambda name: f'{DATA}\ngetproperty {q(name)}'
    # _-lY is the only ability path (key and mouse).
    prefix(player, method('_-lY'), f'{guard("easyMundaneGuard")}\niffalse easyAbility\n{error_sound}\nreturnvoid\neasyAbility:')
    # Every click teleports through teleportTo; a typed /teleport goes straight to the server as chat (_-Ck).
    prefix(player, method('teleportTo'), f'{guard("easyTeleportGuard")}\niffalse easyTeleport\n{error_sound}\npushfalse\nreturnvalue\neasyTeleport:')
    prefix(network, method('_-Ck'), f'''{guard("easyTeleportGuard")}
    iffalse easyText
    getlocal1
    callproperty QName(Namespace("http://adobe.com/AS3/2006/builtin"), "toLowerCase"), 0
    pushstring "^\\\\s*/teleport(\\\\s|$)"
    callproperty QName(Namespace("http://adobe.com/AS3/2006/builtin"), "search"), 1
    pushbyte 0
    ifne easyText
    {error_sound}
    returnvoid
    easyText:''')
    # The server counts a potion against Thirsty only when it leaves the character's own inventory (_-iA is the inventory's owner).
    add_method(slot_, 'easyThirsty', [], f'''getlocal0
    pushscope
    {guard('easyThirstyGuard')}
    iffalse allowed
    getlex {q('ObjectLibrary', OBJECTS)}
    getproperty {q('_-QF')}
    getlocal0
    getproperty {q('objectType_')}
    getproperty {INDEX}
    coerce {q('XML')}
    setlocal1
    getlocal1
    iffalse allowed
    getlocal1
    pushstring "Potion"
    callproperty QName(Namespace("http://adobe.com/AS3/2006/builtin"), "hasOwnProperty"), 1
    iffalse allowed
    getlocal0
    getproperty {q('_-e9')}
    getproperty {q('_-iA')}
    getlocal0
    getproperty {q('_-e9')}
    getproperty {q('gs_')}
    getproperty {q('map_')}
    getproperty {q('player_')}
    ifne allowed
    pushtrue
    returnvalue
    allowed:
    pushfalse
    returnvalue''', returns=q('Boolean'))
    condition = lambda bit: f'getlocal2\ngetproperty {q("_-9B")}\ngetlex {q("ConditionEffect", "com.company.assembleegameclient.util")}\ngetproperty {q(bit)}\nbitand\npushbyte 0\nifne loop'
    add_method(slot_, 'easyWasted', [], f'''getlocal0
    pushscope
    getlex {q('ObjectLibrary', OBJECTS)}
    getproperty {q('_-QF')}
    getlocal0
    getproperty {q('objectType_')}
    getproperty {INDEX}
    coerce {q('XML')}
    setlocal1
    getlocal1
    iffalse allowed
    getlocal1
    pushstring "Consumable"
    callproperty QName(Namespace("http://adobe.com/AS3/2006/builtin"), "hasOwnProperty"), 1
    iffalse allowed
    getlocal0
    getproperty {q('_-e9')}
    getproperty {q('gs_')}
    getproperty {q('map_')}
    getproperty {q('player_')}
    coerce {player_type}
    setlocal2
    getlocal2
    iffalse allowed
    getlocal1
    getproperty {q('Activate')}
    coerce_a
    setlocal3
    pushbyte 0
    setlocal 4
    pushfalse
    setlocal 6
    loop:
    hasnext2 3, 4
    iffalse checked
    getlocal3
    getlocal 4
    nextvalue
    coerce_s
    setlocal 5
    pushtrue
    setlocal 6
    getlocal 5
    pushstring "Heal"
    ifeq hp
    getlocal 5
    pushstring "HealNova"
    ifeq hp
    getlocal 5
    pushstring "Magic"
    ifeq mp
    getlocal 5
    pushstring "MagicNova"
    ifeq mp
    jump allowed
    hp:
    getlocal2
    getproperty {q('_-aY')}
    getlocal2
    getproperty {q('_-LT')}
    ifge loop
    {condition('_-q-')}
    jump allowed
    mp:
    getlocal2
    getproperty {q('_-86')}
    getlocal2
    getproperty {q('_-a7')}
    ifge loop
    {condition('_-IT')}
    allowed:
    pushfalse
    returnvalue
    checked:
    getlocal 6
    returnvalue''', locals_=7, returns=q('Boolean'))
    # A full-inventory bag double-click swaps with matching gear (_-0Av); Bag Swap Off refuses it instead.
    edit(slot_, method('_-00W', lambda n: private(n, UI + ':_-E6')), f'callpropvoid        {private("_-0Av", UI + ":_-E6")}, 1',
         f'callpropvoid        {q("easyBagSwap")}, 1')
    add_method(slot_, 'easyBagSwap', [q('_-E6', UI)], f'''getlocal0
    pushscope
    {DATA}
    getproperty {q('easyBagSwap')}
    iftrue allowed
    {error_sound}
    returnvoid
    allowed:
    getlocal0
    getlocal1
    callpropvoid {private('_-0Av', UI + ':_-E6')}, 1
    returnvoid''')

    # Health bars sit under the feet (posS_[3], posS_[4]); _-LT is maxHP_ and _-aY is hp_.
    bar = lambda color, width: f'''getlocal1
    findpropstrict {q('GraphicsSolidFill', 'flash.display')}
    pushint {color}
    constructprop {q('GraphicsSolidFill', 'flash.display')}, 1
    callpropvoid {PUSH}, 1
    getlocal1
    findpropstrict {q('GraphicsPath', 'flash.display')}
    getlex {q('_-9e', 'com.company.util')}
    getproperty {q('_-H2')}
    getlex {q('Vector', '__AS3__.vec')}
    getlex {q('Number')}
    applytype 1
    pushbyte 8
    construct 1
''' + ''.join(f'dup\npushbyte {i}\n{v}\nsetproperty {INDEX}\n' for i, v in enumerate(
        ['getlocal2', 'getlocal3', f'getlocal2\n{width}\nadd', 'getlocal3', f'getlocal2\n{width}\nadd', 'getlocal3\npushbyte 3\nadd', 'getlocal2', 'getlocal3\npushbyte 3\nadd'])) + f'''constructprop {q('GraphicsPath', 'flash.display')}, 2
    callpropvoid {PUSH}, 1\n'''
    pos = lambda index: f'getlocal0\ngetproperty {q("_-bY")}\npushbyte {index}\ngetproperty {INDEX}'
    add_method(objects, 'easyHealthBar', [f'TypeName({q("Vector", "__AS3__.vec")}<{q("IGraphicsData", "flash.display")}>)'], f'''getlocal0
    pushscope
    getlocal0
    getproperty {q('_-LT')}
    pushbyte 0
    ifle done
    getlocal0
    getproperty {q('size_')}
    pushbyte 0
    ifle done
    getlocal0
    istype {player_type}
    iffalse enemy
    {DATA}
    getlocal0
    getlocal0
    getproperty {q('map_')}
    getproperty {q('player_')}
    ifstrictne other
    getproperty {q('easyBarsSelf')}
    iffalse done
    jump draw
    other:
    getproperty {q('easyBarsPlayers')}
    iffalse done
    jump draw
    enemy:
    getlocal0
    getproperty {q('props_')}
    getproperty {q('isEnemy_')}
    iffalse done
    {DATA}
    getproperty {q('easyBarsEnemies')}
    iffalse done
    draw:
    {pos(3)}
    pushbyte 15
    subtract
    setlocal2
    {pos(4)}
    pushbyte 2
    add
    setlocal3
    {bar(0x202020, 'pushbyte 30')}
    {bar(0xE03030, f"pushbyte 30{chr(10)}getlocal0{chr(10)}getproperty {q('_-aY')}{chr(10)}multiply{chr(10)}getlocal0{chr(10)}getproperty {q('_-LT')}{chr(10)}divide")}
    getlocal1
    getlex {q('_-9e', 'com.company.util')}
    getproperty {q('END_FILL')}
    callpropvoid {PUSH}, 1
    done:
    returnvoid''', locals_=4)
    edit(objects, method('draw'), 'L470:\n      returnvoid', 'L470:\n' + instructions(f'getlocal0\ngetlocal1\ncallpropvoid {q("easyHealthBar")}, 1') + '      returnvoid')
    # Objects drawn as 3D models (towers such as Dr Terrible's turrets) return before L470.
    model = f'callpropvoid        {q("draw")}, 4\n'
    edit(objects, method('draw'), model, model + instructions(f'getlocal0\ngetlocal1\ncallpropvoid {q("easyHealthBar")}, 1'))

    # Fades green to yellow to red with the HP the hit leaves, which the server's next status has not reported yet; purple still marks ignored armor.
    add_method(objects, 'easyDamageColor', [q('int')], f'''getlocal0
    pushscope
    pushint 16711680
    setlocal2
    {DATA}
    getproperty {q('easyDamageColor')}
    iffalse done
    getlocal0
    getproperty {q('props_')}
    getproperty {q('isEnemy_')}
    iffalse done
    getlex {q('Math')}
    pushbyte 0
    getlocal0
    getproperty {q('_-aY')}
    getlocal1
    subtract
    callproperty {q('max')}, 2
    pushbyte 100
    multiply
    getlocal0
    getproperty {q('_-LT')}
    divide
    convert_i
    setlocal3
    getlocal3
    pushbyte 50
    ifgt healthy
    getlocal2
    getlocal3
    pushshort {0x500}
    multiply
    add
    returnvalue
    healthy:
    pushint {0xFF00}
    pushbyte 100
    getlocal3
    subtract
    pushint {0x50000}
    multiply
    add
    returnvalue
    done:
    getlocal2
    returnvalue''', locals_=4, returns=q('uint'))
    red = 'L572:\n      pushint             16711680\n'
    edit(objects, method('damage'), red, 'L572:\n' + instructions(f'getlocal0\ngetlocal2\ncallproperty {q("easyDamageColor")}, 1'))

    # Chat and minimap teleports take priority; only the map casts via the same Player method and coordinates as Space.
    edit(chat, method('_-x5', lambda n: private(n, UI + ':_-4D#0')),
         f'callproperty        {q("_-0Hu")}, 0\n      coerce              {q("TextBlock", "flash.text.engine")}\n      setlocal            6\n',
         f'callproperty        {q("_-0Hu")}, 0\n      coerce              {q("TextBlock", "flash.text.engine")}\n      setlocal            6\n'
         + instructions(f'getlocal 6\ngetlocal 5\nsetproperty {q("userData")}'))
    add_method(chat, 'easyTarget', [mouse], f'''getlocal0
    pushscope
    pushbyte -1
    setlocal2
    loop:
    inclocal_i 2
    getlocal2
    getlocal0
    getproperty {q('_-01P')}
    getproperty {q('numChildren')}
    ifge missing
    getlocal0
    getproperty {q('_-01P')}
    getlocal2
    callproperty {q('getChildAt')}, 1
    coerce {q('DisplayObjectContainer', 'flash.display')}
    setlocal3
    getlocal3
    getproperty {q('visible')}
    iffalse loop
    getlocal3
    getlocal1
    getproperty {q('stageX')}
    getlocal1
    getproperty {q('stageY')}
    callproperty {q('hitTestPoint')}, 2
    iffalse loop
    getlocal3
    pushbyte 0
    callproperty {q('getChildAt')}, 1
    astype {q('TextLine', 'flash.text.engine')}
    setlocal 4
    getlocal 4
    iffalse loop
    getlocal 4
    getproperty {q('textBlock')}
    getproperty {q('userData')}
    astype {q('_-0At', UI)}
    setlocal 4
    getlocal 4
    iffalse loop
    getlocal 4
    getproperty {q('name_')}
    returnvalue
    missing:
    pushnull
    returnvalue''', locals_=5, returns=q('String'))
    add_method(world, 'easyPlayer', [q('String')], f'''getlocal0
    pushscope
    pushbyte 0
    setlocal2
    getlocal0
    getproperty {q('goDict_')}
    coerce_a
    setlocal3
    loop:
    hasnext2 3, 2
    iffalse missing
    getlocal3
    getlocal2
    nextvalue
    astype {player_type}
    setlocal 4
    getlocal 4
    iffalse loop
    getlocal 4
    getproperty {q('name_')}
    getlocal1
    ifne loop
    getlocal 4
    returnvalue
    missing:
    pushnull
    returnvalue''', locals_=5, returns=player_type)
    add_method(minimap, 'easyTarget', [], f'''getlocal0
    pushscope
    getlocal0
    callpropvoid {q('draw')}, 0
    getlocal0
    getproperty {private('_-nC', UI + ':_-ej#0')}
    getproperty {q('length')}
    pushbyte 0
    ifeq missing
    getlocal0
    getproperty {private('_-nC', UI + ':_-ej#0')}
    pushbyte 0
    getproperty {INDEX}
    returnvalue
    missing:
    pushnull
    returnvalue''', locals_=1, returns=player_type)
    # Bag types by rarity (brown, purple, blue, cyan, white) as packaged by the server; one world scan, then rarer passes draw on top.
    # The server only sends objects within 20 tiles, so seen bags are remembered per map name (surviving trips to the Nexus)
    # until 60 s after first sight (the server's bag lifetime), or until their spot is back within 18 tiles (a latency margin) without them.
    memory = lambda name: f'getlex {q("_-ej", UI)}\ngetproperty {q(name)}'
    static_slot(minimap, 'easyBagMap', q('String'))
    static_slot(minimap, 'easyBagZones', q('Object'))
    prefix(minimap, ' cinit\n', f'getlocal0\nnewobject 0\nsetproperty {q("easyBagZones")}')
    static_slot(minimap, 'easyBagSeen', q('Object'))
    static_slot(minimap, 'easyBagObjects', q('Object'))
    # GameObject.dispose nulls texture_ when a bag leaves sight, so remembered bags keep their own copy.
    static_slot(minimap, 'easyBagTextures', q('Object'))
    object_id = f'getlocal 5\ngetproperty {q("objectId_")}'
    distance = lambda axis: f'''getlocal 5
    getproperty {q(axis)}
    getlocal0
    getproperty {q('map_')}
    getproperty {q('player_')}
    getproperty {q(axis)}
    subtract
    dup
    multiply'''
    matrix = lambda axis, x, y: f'''getlocal0
    getproperty {private('_-6q', UI + ':_-ej#0')}
    getproperty {q(x)}
    getlocal 5
    getproperty {q('x_')}
    multiply
    getlocal0
    getproperty {private('_-6q', UI + ':_-ej#0')}
    getproperty {q(y)}
    getlocal 5
    getproperty {q('y_')}
    multiply
    add
    getlocal0
    getproperty {private('_-6q', UI + ':_-ej#0')}
    getproperty {q('t' + axis)}
    add'''
    outside = lambda local, size: f'''getlex {q('Math')}
    getlocal {local}
    callproperty {q('abs')}, 1
    getlocal0
    getproperty {q(size)}
    pushbyte 2
    divide
    pushbyte 4
    subtract
    ifgt loop'''
    texture_scale = lambda side: f'pushbyte 8\ngetlocal 5\ngetproperty {q("texture_")}\ngetproperty {q(side)}\ndivide'
    add_method(minimap, 'easyBags', [q('Graphics', 'flash.display')], f'''getlocal0
    pushscope
    {DATA}
    getproperty {q('easyMinimapBags')}
    convert_i
    setlocal2
    pushshort 1280
    pushshort 1283
    pushshort 1287
    pushshort 1288
    pushshort 1289
    newarray 5
    setlocal 8
    newarray 0
    setlocal 9
    newobject 0
    setlocal 10
    newobject 0
    setlocal 12
    findpropstrict {q('getTimer', 'flash.utils')}
    callproperty {q('getTimer', 'flash.utils')}, 0
    setlocal 11
    {memory('easyBagMap')}
    getlocal0
    getproperty {q('map_')}
    getproperty {q('name_')}
    ifstricteq same
    {memory('easyBagZones')}
    {memory('easyBagMap')}
    {memory('easyBagSeen')}
    {memory('easyBagObjects')}
    {memory('easyBagTextures')}
    newarray 3
    setproperty {INDEX}
    getlex {q('_-ej', UI)}
    getlocal0
    getproperty {q('map_')}
    getproperty {q('name_')}
    setproperty {q('easyBagMap')}
    {memory('easyBagZones')}
    getlocal0
    getproperty {q('map_')}
    getproperty {q('name_')}
    getproperty {INDEX}
    dup
    iftrue known
    pop
    newobject 0
    newobject 0
    newobject 0
    newarray 3
    known:
    coerce_a
    setlocal 13
    getlex {q('_-ej', UI)}
    getlocal 13
    pushbyte 0
    getproperty {INDEX}
    setproperty {q('easyBagSeen')}
    getlex {q('_-ej', UI)}
    getlocal 13
    pushbyte 1
    getproperty {INDEX}
    setproperty {q('easyBagObjects')}
    getlex {q('_-ej', UI)}
    getlocal 13
    pushbyte 2
    getproperty {INDEX}
    setproperty {q('easyBagTextures')}
    same:
    pushbyte 0
    setlocal3
    getlocal0
    getproperty {q('map_')}
    getproperty {q('goDict_')}
    coerce_a
    setlocal 4
    collect:
    hasnext2 4, 3
    iffalse recall
    getlocal 4
    getlocal3
    nextvalue
    astype {q('GameObject', OBJECTS)}
    setlocal 5
    getlocal 5
    iffalse collect
    getlocal 8
    getlocal 5
    getproperty {q('objectType_')}
    callproperty {PUSH.replace('"push"', '"indexOf"')}, 1
    pushbyte 0
    iflt collect
    getlocal 9
    getlocal 5
    callpropvoid {PUSH}, 1
    getlocal 10
    {object_id}
    getlocal 5
    setproperty {INDEX}
    getlocal 12
    {object_id}
    getlocal 5
    getproperty {q('texture_')}
    setproperty {INDEX}
    {memory('easyBagSeen')}
    {object_id}
    {memory('easyBagSeen')}
    {object_id}
    getproperty {INDEX}
    dup
    iftrue seen
    pop
    getlocal 11
    seen:
    setproperty {INDEX}
    jump collect
    recall:
    pushbyte 0
    setlocal3
    {memory('easyBagObjects')}
    coerce_a
    setlocal 4
    remembered:
    hasnext2 4, 3
    iffalse store
    getlocal 4
    getlocal3
    nextvalue
    coerce {q('GameObject', OBJECTS)}
    setlocal 5
    getlocal0
    getproperty {q('map_')}
    getproperty {q('goDict_')}
    {object_id}
    getproperty {INDEX}
    iftrue remembered
    getlocal 11
    {memory('easyBagSeen')}
    {object_id}
    getproperty {INDEX}
    subtract
    pushint 60000
    ifgt remembered
    {distance('x_')}
    {distance('y_')}
    add
    pushshort 324
    iflt remembered
    getlocal 10
    {object_id}
    getlocal 5
    setproperty {INDEX}
    getlocal 12
    {object_id}
    {memory('easyBagTextures')}
    {object_id}
    getproperty {INDEX}
    setproperty {INDEX}
    getlocal 5
    getlocal 12
    {object_id}
    getproperty {INDEX}
    setproperty {q('texture_')}
    getlocal 9
    getlocal 5
    callpropvoid {PUSH}, 1
    jump remembered
    store:
    getlex {q('_-ej', UI)}
    getlocal 10
    setproperty {q('easyBagObjects')}
    getlex {q('_-ej', UI)}
    getlocal 12
    setproperty {q('easyBagTextures')}
    rank:
    getlocal2
    pushbyte 5
    ifge done
    pushbyte 0
    setlocal3
    loop:
    getlocal3
    getlocal 9
    getproperty {q('length')}
    ifge next
    getlocal 9
    getlocal3
    getproperty {INDEX}
    coerce {q('GameObject', OBJECTS)}
    setlocal 5
    inclocal_i 3
    getlocal 5
    getproperty {q('objectType_')}
    getlocal 8
    getlocal2
    getproperty {INDEX}
    ifne loop
    getlocal 5
    getproperty {q('texture_')}
    iffalse loop
    {matrix('x', 'a', 'c')}
    setlocal 6
    {matrix('y', 'b', 'd')}
    setlocal 7
    {outside(6, 'w_')}
    {outside(7, 'h_')}
    getlocal1
    getlocal 5
    getproperty {q('texture_')}
    findpropstrict {q('Matrix', 'flash.geom')}
    {texture_scale('width')}
    pushbyte 0
    pushbyte 0
    {texture_scale('height')}
    getlocal 6
    pushbyte 4
    subtract
    getlocal 7
    pushbyte 4
    subtract
    constructprop {q('Matrix', 'flash.geom')}, 6
    pushfalse
    callpropvoid {q('beginBitmapFill')}, 3
    getlocal1
    getlocal 6
    pushbyte 4
    subtract
    getlocal 7
    pushbyte 4
    subtract
    pushbyte 8
    pushbyte 8
    callpropvoid {q('drawRect')}, 4
    getlocal1
    callpropvoid {q('endFill')}, 0
    jump loop
    next:
    inclocal_i 2
    jump rank
    done:
    returnvoid''', locals_=14)
    # The player arrow (_-PT) is drawn after the entity dots, so bags go just before it and stay under the arrow.
    arrow = f'      getlocal0\n      getproperty         {private("_-PT", UI + ":_-ej#0")}\n      callpropvoid        {q("identity")}, 0\n'
    edit(minimap, method('draw'), arrow, instructions(f'getlocal0\ngetlocal 7\ncallpropvoid {q("easyBags")}, 1') + arrow)
    error = lambda text: f'''getlocal0
    getproperty {q('textBox_')}
    getlex {q('Parameters', PARAMETERS)}
    getproperty {q('_-kX')}
    {text}
    callpropvoid {q('addText')}, 2
    returnvoid'''
    add_method(game, 'easyRightClick', [mouse], f'''getlocal0
    pushscope
    getlocal0
    getproperty {q('map_')}
    getproperty {q('player_')}
    coerce {player_type}
    setlocal2
    getlocal2
    iffalse done
    getlocal0
    getproperty {q('textBox_')}
    getlocal1
    callproperty {q('easyTarget')}, 1
    coerce_s
    setlocal3
    getlocal3
    iffalse minimap
    getlocal0
    getproperty {q('map_')}
    getlocal3
    callproperty {q('easyPlayer')}, 1
    coerce {player_type}
    setlocal 4
    getlocal 4
    iftrue teleport
    {error('pushstring "Can not teleport to "' + chr(10) + 'getlocal3' + chr(10) + 'add' + chr(10) + 'pushstring ": not in this area."' + chr(10) + 'add')}
    minimap:
    getlocal1
    getproperty {q('target')}
    astype {q('DisplayObject', 'flash.display')}
    setlocal 5
    ancestors:
    getlocal 5
    iffalse done
    getlocal 5
    istype {q('_-ej', UI)}
    iftrue found
    getlocal 5
    getlocal0
    getproperty {q('map_')}
    ifeq cast
    getlocal 5
    getproperty {q('parent')}
    setlocal 5
    jump ancestors
    cast:
    {DATA}
    getproperty {q('easyRightCast')}
    iffalse done
    getlocal2
    getlocal 5
    getproperty {q('mouseX')}
    getlocal 5
    getproperty {q('mouseY')}
    callpropvoid {q('_-lY')}, 2
    returnvoid
    found:
    getlocal 5
    astype {q('_-ej', UI)}
    callproperty {q('easyTarget')}, 0
    coerce {player_type}
    setlocal 4
    getlocal 4
    iffalse done
    teleport:
    getlocal0
    getproperty {q('map_')}
    getproperty {q('allowPlayerTeleport_')}
    iftrue allowed
    {error('pushstring "You can not teleport here."')}
    allowed:
    getlocal2
    getlocal 4
    callpropvoid {q('teleportTo')}, 1
    done:
    returnvoid''', locals_=6)
    listen = lambda verb: f'getlocal0\ngetproperty {q("stage")}\npushstring "rightMouseDown"\ngetlocal0\ngetproperty {q("easyRightClick")}\ncallpropvoid {q(verb)}, 2'
    prefix(game, method('onAddedToStage'), listen('addEventListener'))
    prefix(game, method('onRemovedFromStage'), listen('removeEventListener'))
    # The 2012 idle timer only resets on mouse moves and keys; clicking to shoot also counts here.
    clicks = lambda sprite, verb: f'{sprite}\ngetproperty {q("stage")}\ngetlex {mouse}\ngetproperty {q("MOUSE_DOWN")}\ngetlocal0\ngetproperty {private("onMouseMove", "com.company.assembleegameclient.game:_-0H-")}\ncallpropvoid {q(verb)}, 2'
    prefix(idle, method('start'), clicks('getlocal1', 'addEventListener'))
    prefix(idle, method('stop'), clicks(f'getlocal0\ngetproperty {q("gs_")}', 'removeEventListener'))
    # Holding the button or autofire sends no input events, so every shot also counts as activity.
    prefix(player, method('_-GY', lambda n: private(n, 'com.company.assembleegameclient.objects:Player#0')),
           f'getlocal0\ngetproperty {q("map_")}\ngetproperty {q("gs_")}\ngetproperty {q("_-0HR")}\npushbyte 0\nsetproperty {q("_-78")}')
    # Gameplay advances by getTimer elapsed time, so a faster stage only adds frames; only differing values are written.
    stage, rate = f'getlocal0\ngetproperty {q("stage")}\n', f'{DATA}\ngetproperty {q("easyFrameRate")}\n'
    prefix(game, method('onEnterFrame', lambda n: private(n, 'com.company.assembleegameclient.game:GameSprite/instance')),
           f'{stage}getproperty {q("frameRate")}\n{rate}ifeq easyFrameRateSet\n{stage}{rate}setproperty {q("frameRate")}\neasyFrameRateSet:')

    # Up/Down in the chat input recall this session's last 20 sent lines; the static list survives map changes.
    box, field = q('_-4D', UI), private('_-bn', UI + ':_-4D#0')
    static_slot(chat, 'easyHistory', q('Array'))
    static_slot(chat, 'easyHistoryIndex', q('int'))
    prefix(chat, ' cinit\n', f'getlocal0\nnewarray 0\nsetproperty {q("easyHistory")}')
    prefix(chat, method('_-0CX', lambda n: private(n, UI + ':_-4D#0')),
           f'getlex {box}\ngetlex {box}\ngetproperty {q("easyHistory")}\ngetproperty {q("length")}\nsetproperty {q("easyHistoryIndex")}')
    prefix(chat, method('_-0-e', lambda n: private(n, UI + ':_-4D#0')), f'getlocal0\ngetlocal1\ncallpropvoid {q("easyHistoryKey")}, 1')
    sent = f'      callpropvoid        {q("_-Ck")}, 1\n'
    edit(chat, method('_-0-e', lambda n: private(n, UI + ':_-4D#0')), sent,
         instructions(f'dup\ngetlocal0\nswap\ncallpropvoid {q("easyRecord")}, 1') + sent)
    add_method(chat, 'easyRecord', [q('String')], f'''getlocal0
    pushscope
    getlex {box}
    getlex {box}
    getproperty {q('easyHistory')}
    getlocal1
    callproperty {q('concat')}, 1
    pushbyte -20
    callproperty {q('slice')}, 1
    setproperty {q('easyHistory')}
    returnvoid''')
    add_method(chat, 'easyHistoryKey', [q('KeyboardEvent', 'flash.events')], f'''getlocal0
    pushscope
    getlex {box}
    getproperty {q('easyHistoryIndex')}
    setlocal2
    getlocal1
    getproperty {q('keyCode')}
    pushbyte 38
    ifne down
    getlocal2
    pushbyte 0
    ifle done
    declocal_i 2
    jump show
    down:
    getlocal1
    getproperty {q('keyCode')}
    pushbyte 40
    ifne done
    getlocal2
    getlex {box}
    getproperty {q('easyHistory')}
    getproperty {q('length')}
    ifge done
    inclocal_i 2
    show:
    getlex {box}
    getlocal2
    setproperty {q('easyHistoryIndex')}
    getlocal0
    getproperty {field}
    getlex {box}
    getproperty {q('easyHistory')}
    getlocal2
    getproperty {INDEX}
    dup
    iftrue line
    pop
    pushstring ""
    line:
    setproperty {q('text')}
    getlocal0
    getproperty {field}
    dup
    getproperty {q('length')}
    dup
    callpropvoid {q('setSelection')}, 2
    done:
    returnvoid''', locals_=3)

    # The server enables Easy-only chat shortcuts from this self-declared Hello platform.
    send = f'getproperty         {q("_-08")}\n      getlocal2\n      callpropvoid        {q("_-hb")}, 1'
    edit(network, method('_-ux', lambda n: private(n, 'com.company.assembleegameclient.net:_-1f#0')), send,
         instructions(f'getlocal2\npushstring "{PLATFORM}"\nsetproperty {q("playPlatform")}') + '      ' + send)

    # Include the option in draw's cache key so toggling works even at full HP/MP.
    slot(hud_bar, 'easyBarNumbers', q('Boolean'), 'False()')
    numbers = f'{DATA}\ngetproperty {q("easyBarNumbers")}'
    edit(hud_bar, method('draw'), '      returnvoid\n\nL128:\n', instructions(f'''getlocal0
    getproperty {q('easyBarNumbers')}
    {numbers}
    ifne L128
    returnvoid
    L128:
    getlocal0
    {numbers}
    setproperty {q('easyBarNumbers')}'''))

    # _-68 is hover; only the player's HUD (_-TW) should pin the native readout.
    hover = f'getproperty         {q("_-68")}\n'
    edit(hud_bar, method('_-0EJ', lambda n: private(n, UI + ':_-0MY/instance')), hover, hover + instructions(f'''getlocal0
    getproperty {q('parent')}
    istype {q('_-TW', UI)}
    getlocal0
    getproperty {q('easyBarNumbers')}
    bitand
    bitor'''))

    # Twelve rows of 32px only clear the bottom buttons (y=520) at 33px spacing.
    edit(options, method('_-yZ', lambda n: private(n, '_-0CP:Options#0')), 'pushbyte            44\n', 'pushbyte            33\n')
    prefix(options, method('_-RE', lambda n: private(n, '_-0CP:Options#0')), choice('easyZoom', 'Zoom Out', 'How far the camera is zoomed out',
                                           ['100%', '150%', '200%', '250%', '300%'], [f'pushshort {v}\n' for v in [100, 150, 200, 250, 300]])
                   + choice('easyOthers', 'Other Players', 'Opacity of other players and their names',
                            ['100%', '75%', '50%', '25%', '10%', '0%'], [f'pushbyte {v}\n' for v in [100, 75, 50, 25, 10, 0]])
                   + choice('easyAllyShots', 'Ally Projectiles', 'Show projectiles fired by other players',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyOutlines', 'Outlines', 'Black 1-pixel sprite outline',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyGlow', 'Glow', 'Soft glow around sprites (Off is faster)',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyParticles', 'Hit Particles', 'Hit and death particle bursts (Off is faster)',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyEffects', 'Effects', 'Ability and heal particles (Off is faster; AoE warnings stay)',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyFlash', 'Flashing', 'Colour flashes on enemies, such as before they explode (Off is faster)',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyDamageColor', 'Damage Colours', 'Damage numbers on enemies turn from green to red as their HP drops',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + ''.join(choice(name, title, f'Health bar under {who}', ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                             for name, title, who in [('easyBarsSelf', 'My Health Bar', 'your character'),
                                                      ('easyBarsPlayers', 'Player Health Bars', 'other players'),
                                                      ('easyBarsEnemies', 'Enemy Health Bars', 'enemies')])
                   + choice('easyBarNumbers', 'Bar Numbers', 'Always show XP or Fame, HP and MP values on your bars',
                            ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                   + choice('easyFrameRate', 'Frame Rate', 'Frames per second (higher needs a faster PC)',
                            ['60', '120', '144', '240'], [f'pushshort {v}\n' for v in [60, 120, 144, 240]])
                   + choice('easyMinimapBags', 'Minimap Bags', 'Lowest loot bag rarity shown on the minimap',
                            ['Off', 'Brown+', 'Purple+', 'Blue+', 'Cyan+', 'White'], [f'pushbyte {v}\n' for v in [5, 0, 1, 2, 3, 4]]))
    # Input options follow the native Controls rows (_-q9) instead of crowding Graphics.
    end = '      returnvoid\n     end ; code'
    edit(options, method('_-q9', lambda n: private(n, '_-0CP:Options#0')), end,
         instructions(choice('easyRightCast', 'Right-Click Ability', 'Right-click the map to use your ability',
                             ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                      + choice('easyBagSwap', 'Bag Swap', 'Double-click a full-inventory bag item to swap it with your gear',
                               ['On', 'Off'], ['pushtrue\n', 'pushfalse\n'])
                      + ''.join(choice(name, title, f'Refuse to {what}', ['On', 'Off'], ['pushtrue\n', 'pushfalse\n']) for name, title, what in [
                          ('easyMundaneGuard', 'Mundane Guard', 'use abilities, to keep the Mundane fame bonus'),
                          ('easyThirstyGuard', 'Thirsty Guard', 'drink potions from your inventory, to keep the Thirsty fame bonus'),
                          ('easyTeleportGuard', 'Teleport Guard', 'teleport to players, to keep the Boots on the Ground fame bonus')])) + end)


def tags(movie):
    position = 8 + ((5 + 4 * (movie[8] >> 3) + 7) // 8) + 4
    result = [(None, movie[8:position], b'')]
    while position < len(movie):
        header, = struct.unpack_from('<H', movie, position)
        length, size = header & 63, 2
        if length == 63:
            length, = struct.unpack_from('<I', movie, position + 2)
            size = 6
        result.append((header >> 6, movie[position:position + size], movie[position + size:position + size + length]))
        position += size + length
    return result


def build(tools, source):
    if source[:3] == b'CWS':
        source = b'FWS' + source[3:8] + zlib.decompress(source[8:])
    if source[:3] != b'FWS' or struct.unpack_from('<I', source, 4)[0] != len(source):
        raise RuntimeError('Easy Client requires a well-formed 123.5.1 movie')
    parts = tags(source)
    abcs = [index for index, part in enumerate(parts) if part[0] == 82]
    if len(abcs) != 2:
        raise RuntimeError(f'Expected two DoABC tags, found {len(abcs)}')
    tag, _, data = parts[abcs[1]]
    header = data[:data.index(0, 4) + 1]
    with tempfile.TemporaryDirectory(prefix='openrotmg-easy-') as directory:
        stage = Path(directory)
        (stage / 'game.abc').write_bytes(data[len(header):])
        subprocess.run([str(tools / 'rabcdasm'), str(stage / 'game.abc')], check=True)
        transform(stage / 'game')
        subprocess.run([str(tools / 'rabcasm'), str(stage / 'game/game.main.asasm')], check=True)
        data = header + (stage / 'game/game.main.abc').read_bytes()
        parts[abcs[1]] = (tag, struct.pack('<HI', tag << 6 | 63, len(data)), data)
    body = b''.join(head + data for _, head, data in parts)
    return b'FWS' + source[3:4] + struct.pack('<I', len(body) + 8) + body


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tools', type=Path)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    movie = build(args.tools.resolve(), args.input.read_bytes())
    args.output.write_bytes(movie)
    print(f'Easy Client {args.output} ({len(movie)} bytes)')
