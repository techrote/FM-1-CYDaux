import hashlib
import json
import struct


def picker_witness(get, post, control, tap):
    """Exercise the shared screen, not the simulator profile shortcut."""
    def require(condition, message):
        if not condition:
            raise RuntimeError('Direct picker: ' + message)

    def pcm(frames):
        block = post('/api/audio', {'frames': frames})
        magic, version, rate, generation, _, count = struct.unpack('<4sIIIII', block[:24])
        require((magic, version, count, len(block)) == (b'CYDA', 1, frames, 24 + 2*frames), 'PCM envelope')
        return rate, generation, sum(v != 0 for v in struct.unpack(f'<{frames}h', block[24:]))

    def choose(slot):
        state = tap(130, 43)
        require(state['page'] == 6, 'menu not opened')
        return tap(30 + 156*(slot % 2), 45 + 38*(slot // 2))

    control('profile', 'grimoire-native')
    control('transport', 'native')
    require(control('connect')['companionReady'], 'initial Grimoire handshake')
    control('page', 'play')
    control('audio-clock', 'on')
    require(json.loads(post('/api/touch', {'phase':'down','x':160,'y':177}))['noteHeld'], 'initial held note')
    before = pcm(4096)
    require(before[0] == 24000 and before[2] > 0, 'initial Grimoire PCM')
    control('page', 'link')
    link_frame = get('/api/frame.png')
    menu = tap(130, 43)
    require(menu['page'] == 6 and not menu['noteHeld'] and not menu['sequence']['running'], 'menu release')
    menu_frame = get('/api/frame.png')
    require(menu_frame != link_frame, 'picker not rendered')
    back = tap(20, 220)
    require(back['page'] == 3 and back['companionReady'] and back['audio']['generation'] == before[1], 'Back retired live link')
    same = choose(6)
    require(same['profile'] == 'grimoire-native' and same['companionReady'] and same['audio']['generation'] == before[1], 'same choice retired live link')
    retired = choose(5)
    require(retired['profile'] == 'xenoresonator-native' and retired['connection'] == 0 and not retired['companionReady'], 'different choice did not retire link')
    offline = pcm(1024)
    require(offline[1] != before[1] and offline[2] == 0, 'retired engine still sounding')
    require(control('connect')['companionReady'], 'explicit Xenoresonator reconnect')
    control('page', 'play')
    require(pcm(1024)[2] == 0, 'old note replayed')
    json.loads(post('/api/touch', {'phase':'up','x':160,'y':177}))
    require(pcm(1024)[2] == 0, 'retired Up replayed')
    require(json.loads(post('/api/touch', {'phase':'down','x':160,'y':177}))['noteHeld'], 'fresh held note')
    after = pcm(4096)
    require(after[0] == 24000 and after[2] > 0, 'fresh Xenoresonator PCM')
    control('panic')
    require(pcm(1024)[2] == 0, 'Panic tail')
    control('page', 'link')
    legacy = []
    for slot, name in enumerate(('melodee', 'sloop', 'skiff', 'x0x')):
        state = choose(slot)
        require(state['profile'] == name and state['connection'] == 0 and not state['companionReady'], 'legacy direct choice ' + name)
        require(pcm(1024)[2] == 0, 'legacy fabricated audio ' + name)
        legacy.append(name)
    state = choose(4)
    require(state['profile'] == 'zaaggenz-native' and state['connection'] == 0, 'ZaaggenZ direct choice')
    control('transport', 'native')
    require(control('connect')['companionReady'], 'ZaaggenZ handshake')
    control('page', 'play')
    json.loads(post('/api/touch', {'phase':'down','x':160,'y':177}))
    zaag = pcm(4096)
    require(zaag[0] == 44100 and zaag[2] > 0, 'ZaaggenZ PCM/rate')
    control('panic')
    require(pcm(1024)[2] == 0, 'ZaaggenZ Panic tail')
    control('audio-clock', 'off')
    return {'result':'PASS', 'legacy_choices':legacy, 'grimoire_nonzero':before[2],
            'xenoresonator_nonzero':after[2], 'zaaggenz_nonzero':zaag[2],
            'retired_nonzero':offline[2], 'back_and_same_keep_generation':True,
            'picker_frame_sha256':hashlib.sha256(menu_frame).hexdigest(),
            'physical_qualification':False}


def editor_resume_witness(get, post, control, tap):
    """Local studio transitions retain edits, never an active transport or arc."""
    def require(condition, message):
        if not condition:
            raise RuntimeError('Native editor resume: ' + message)

    def pcm(frames):
        block = post('/api/audio', {'frames': frames})
        magic, version, rate, generation, _, count = struct.unpack('<4sIIIII', block[:24])
        require((magic, version, rate, count, len(block)) == (b'CYDA', 1, 24000, frames, 24 + 2*frames), 'PCM envelope')
        return generation, sum(v != 0 for v in struct.unpack(f'<{frames}h', block[24:]))

    def state():
        return json.loads(get('/api/state'))

    def chrono_patch(s):
        v = s['chrono']
        return (v['bpm'], v['warp'], v['variation'], v['preset'],
                [(lane['length'], lane['mask']) for lane in v['lanes']])

    control('chrono', 'on')
    tap(45,193)  # explicit scene reset on the pattern page
    tap(290,30)
    tap(16,48)
    tap(180,10)  # macros
    tap(311,55)
    tap(8,110)
    tap(311,165)
    edited = tap(180,10)  # pattern page
    patch = chrono_patch(edited)
    require(patch[:3] == (220,-60,100), 'macro edit')
    control('audio-clock','on')
    require(tap(45,220)['chrono']['playing'], 'start Chronomorph')
    old, sounding = pcm(4096)
    require(sounding > 0, 'Chronomorph silent before transition')
    control('eco','on')
    quiet_generation, quiet = pcm(1024)
    require(quiet == 0 and quiet_generation == state()['audio']['generation'], 'Ecophon entered sounding')
    require(quiet_generation != old and not state()['chrono']['playing'], 'old Chronomorph transport retained')
    tap(45,193)  # explicit Mutualism reset
    control('audio-clock','on')
    require(tap(45,220)['eco']['running'], 'start Ecophon')
    require(tap(180,10)['eco']['arcActive'], 'start Habitat Arc')
    eco_gen, eco_sounding = pcm(4096)
    require(eco_sounding > 0 and state()['eco']['arcBlock'] > 0, 'Ecophon Arc not advancing')
    tap(153,158)  # manual intervention, full-width values
    intervention = state()['eco']
    require((intervention['fertility'],intervention['pressure']) == (255,255) and not intervention['arcActive'], 'Arc takeover')
    require(tap(180,10)['eco']['arcActive'], 'restart Arc before retirement')
    # Capture a Start gesture without its Up. It must not survive a mode transition.
    post('/api/touch', {'phase':'down','x':45,'y':220})
    returned = control('chrono','on')
    require(not returned['chrono']['playing'] and not returned['audio']['clockRunning'], 'Chronomorph restarted automatically')
    require(chrono_patch(returned) == patch, 'Chronomorph authored patch lost')
    new, quiet = pcm(1024)
    require(new != eco_gen and quiet == 0, 'retired Ecophon PCM')
    control('audio-clock','on')
    require(tap(45,220)['chrono']['playing'], 'explicit Chronomorph start')
    require(any(pcm(4096)[1] > 0 for _ in range(4)), 'explicit Chronomorph resume silent')
    returned = control('eco','on')
    require(not returned['eco']['running'] and not returned['eco']['arcActive'], 'Ecophon restarted automatically')
    for key in ('fertility','sharing','pressure','ticks','resources','births','deaths','gifts','moves','consumed'):
        require(returned['eco'][key] == intervention[key], 'Ecophon state lost: ' + key)
    control('audio-clock','on')
    post('/api/touch', {'phase':'up','x':45,'y':220})
    require(not state()['eco']['running'] and pcm(1024)[1] == 0, 'retired Start replayed')
    require(tap(45,220)['eco']['running'], 'explicit Ecophon start')
    require(any(pcm(4096)[1] > 0 for _ in range(4)), 'explicit Ecophon resume silent')
    control('panic')
    require(pcm(1024)[1] == 0, 'Panic tail')
    control('audio-clock','off')
    control('eco','off')
    return {'result':'PASS','chrono_patch_retained':True,'eco_state_retained':True,
            'arc_takeover':True,'arc_retired':True,'stale_start_refused':True,'physical_qualification':False}
