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
    catalogue = catalogue_picker_witness(get, post, control, tap)
    return {'result':'PASS', 'catalogue':catalogue, 'legacy_choices':legacy, 'grimoire_nonzero':before[2],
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


def catalogue_picker_witness(get, post, control, tap):
    """Walk real registry pages; speech profiles require an external endpoint."""
    def require(condition, message):
        if not condition:
            raise RuntimeError('Catalogue picker: ' + message)

    def pcm(frames):
        block = post('/api/audio', {'frames': frames})
        magic, version, rate, generation, _, count = struct.unpack('<4sIIIII', block[:24])
        require((magic, version, count, len(block)) == (b'CYDA', 1, frames, 24 + 2*frames), 'PCM envelope')
        return generation, sum(v != 0 for v in struct.unpack(f'<{frames}h', block[24:]))

    control('profile', 'grimoire-native')
    control('transport', 'native')
    live = control('connect')
    require(live['companionReady'], 'Grimoire handshake')
    ids = [p['id'] for p in live['profiles']]
    require(len(ids) == len(set(ids)) and ids[:7] == [
        'melodee', 'sloop', 'skiff', 'x0x', 'zaaggenz-native',
        'xenoresonator-native', 'grimoire-native'], 'legacy registry identities/order')
    speech = [name for name in ('voxform-native', 'glossolalia-native') if name in ids]
    require(len(speech) in (0, 2), 'partial speech registry')
    require(len(ids) == 7 + len(speech), 'unexpected registry requires explicit qualification')
    control('page', 'play')
    control('audio-clock', 'on')
    post('/api/touch', {'phase':'down', 'x':160, 'y':177})
    generation, sounding = pcm(4096)
    require(sounding > 0, 'initial actual Grimoire audio')
    control('page', 'link')
    state = tap(130, 43)
    require(state['page'] == 6 and not state['noteHeld'], 'open selector releases note')
    first = get('/api/frame.png')
    # Exercise the otherwise unused second page with the real speech registry.
    state = tap(268, 220)
    if speech:
        second = get('/api/frame.png')
        require(second != first and state['page'] == 6, 'second page not rendered')
        require(get('/api/frame.png') == second, 'unstable second page')
        state = tap(185, 45)  # empty second cell on page two
        require(state['page'] == 6 and state['profile'] == 'grimoire-native', 'empty cell selected')
        require(tap(268, 220)['page'] == 6 and get('/api/frame.png') == second, 'last page overflow')
        require(tap(150, 220)['page'] == 6 and get('/api/frame.png') == first, 'Previous did not restore page')
    else:
        require(state['page'] == 6 and get('/api/frame.png') == first, 'single-page Next changed selector')
    require(tap(150, 220)['page'] == 6 and get('/api/frame.png') == first, 'first page underflow')
    require(tap(20, 220)['companionReady'], 'Back retired connection')
    current = ids.index('grimoire-native')
    # Starting with a sounding-capable profile, visit every other registry
    # entry through the shared UI, never the simulator profile shortcut.
    visited = []
    for index in list(range(len(ids))) + [ids.index('grimoire-native')]:
        require(tap(130, 43)['page'] == 6, 'open catalogue')
        page, target = current // 8, index // 8
        while page < target:
            require(tap(268, 220)['page'] == 6, 'Next page'); page += 1
        while page > target:
            require(tap(150, 220)['page'] == 6, 'Previous page'); page -= 1
        slot = index % 8
        state = tap(30 + 156*(slot % 2), 45 + 38*(slot // 2))
        require(state['page'] == 3 and state['profile'] == ids[index], 'wrong selected identity')
        require(state['connection'] == 0 and not state['companionReady'], 'unexpected ready link after profile change')
        require(not state['noteHeld'] and not state['sequence']['running'], 'retired gesture/sequence')
        new_generation, activity = pcm(1024)
        require(activity == 0, 'retired or fabricated PCM')
        if not visited:
            require(new_generation != generation, 'old engine generation not retired')
        if ids[index] in speech:
            require(not state['telemetryAvailable'] and state['audio']['mode'] == 'no-audio-engine', 'fabricated speech state')
            # Native audio is unavailable until an actual speech engine exists.
            # Do not treat a selectable map as an implemented local DSP route.
            control('transport', 'native')
            state = control('connect')
            require(state['connection'] == 3 and not state['companionReady'], 'unsupported speech native connection')
            require(not any(c['enabled'] for c in state['controls']), 'unconfirmed speech controls enabled')
            require(pcm(1024)[1] == 0, 'speech profile fabricated native PCM')
        visited.append(ids[index])
        current = index
    control('transport', 'native')
    require(control('connect')['companionReady'], 'return Grimoire handshake')
    control('page', 'play')
    control('audio-clock', 'on')
    require(pcm(1024)[1] == 0, 'retired note replay')
    post('/api/touch', {'phase':'down', 'x':160, 'y':177})
    require(pcm(4096)[1] > 0, 'fresh Grimoire gesture silent')
    control('panic')
    require(pcm(1024)[1] == 0, 'Panic tail')
    control('audio-clock', 'off')
    return {'result':'PASS', 'profiles':ids, 'visited':visited,
            'speech_native_absence_checked':speech, 'physical_qualification':False}
