"""Scenario: a three-floor transit hub at rush hour.

You spawn on the CONCOURSE. Below is an underground SUBWAY platform so long
its ends disappear into the dark; above is the BUS TERMINAL. Your phone
gives you a randomized task: catch a specific train direction, or a
specific numbered bus before it departs. Stairs connect the floors — but
not for wheelchair users, who must use the elevator, and must ask the bus
driver to deploy the ramp. Every floor is packed with people; shove
through them and they get loud about it.
"""
if __package__ in (None, ''):    # file was run directly, not imported
    raise SystemExit('This file is part of the game and cannot be run by itself.\n'
                     'Run the game from the project folder with:  python main.py')

import random

from ursina import (Entity, Text, Color, Vec3, camera, time as utime,
                    distance_xz, destroy, invoke, curve)

from .base_scenario import BaseScenario
from .config import STATE

CROWD_PER_FLOOR = 130        # stands in for the ~500-person rush-hour crush
FLOOR_Y = {'subway': -8, 'concourse': 0, 'bus': 8}
# bus geometry (local to each bus): the floor is a real step up from the
# ground, and the door is an actual opening the ramp unfolds from
BUS_FLOOR = .6
BUS_DOOR_Z = 3.0
BUS_DOOR_W = 1.6
BUS_RAMP_LEN = 2.6          # ~13 degree slope from a .6 m floor
RAMP_STOWED = 90            # hinge angle: folded up flat against the door
RAMP_DOWN = -13.3           # hinge angle: outer lip resting on the ground
RAMP_DEPLOY_TIME = 5        # the driver kneels the bus and unfolds the ramp
BOARD_RADIUS = 2.6
YELLS = ['HEY!', 'Watch it!!', 'Excuse YOU.', 'Seriously?!', 'OW — look up!']

SHIRTS = [Color(.6, .25, .25, 1), Color(.25, .35, .6, 1), Color(.3, .5, .35, 1),
          Color(.55, .5, .2, 1), Color(.45, .3, .5, 1), Color(.35, .35, .4, 1)]


class CrowdPerson(Entity):
    """A cheap 3-part commuter (there are hundreds; the full rig would melt
    the frame rate). Some wander; all get angry when bumped."""

    def __init__(self, mover=False, **kwargs):
        super().__init__(**kwargs)
        shirt = random.choice(SHIRTS)
        self.body = Entity(parent=self, model='cube', y=.85,
                           scale=(.45, 1.7, .3), color=shirt)
        self.base_color = shirt
        Entity(parent=self, model='sphere', y=1.85, scale=.32,
               color=random.choice([Color(.9, .75, .6, 1), Color(.7, .5, .38, 1),
                                    Color(.5, .35, .25, 1)]))
        self.rotation_y = random.uniform(0, 360)
        self.mover = mover
        if mover:
            self.home = Vec3(self.position)
            self.goal = self._new_goal()
        self.next_bump = 0
        self.yell = None

    def _new_goal(self):
        return self.home + Vec3(random.uniform(-6, 6), 0, random.uniform(-6, 6))

    def update(self):
        if not self.mover:
            return
        d = self.goal - self.position
        d.y = 0
        if d.length() < .5:
            self.goal = self._new_goal()
            return
        self.position += d.normalized() * 1.1 * utime.dt
        self.look_at(self.position + d)

    def bumped(self, t):
        if t < self.next_bump:
            return False
        self.next_bump = t + 3
        self.body.color = Color(.9, .25, .2, 1)
        invoke(setattr, self.body, 'color', self.base_color, delay=1.2)
        if self.yell:
            destroy(self.yell)
        self.yell = Text(parent=self, text=random.choice(YELLS), y=2.4,
                         origin=(0, 0), scale=9, billboard=True,
                         color=Color(1, .3, .25, 1))
        self.yell.setLightOff()
        destroy(self.yell, delay=1.6)
        # they shove back / step away, glaring
        away = self.position - Vec3(0, 0, 0)
        return True


class TransitHubScenario(BaseScenario):
    player_start = (0, 0, -8)
    sky_color = Color(.05, .05, .08, 1)      # underground: no sky

    # ------------------------------------------------------------------ build
    def build(self):
        from . import world
        self.lights = world.indoor_lights()
        self.t = 0
        self.bumps = 0
        self.crowd = []
        self.announced = set()

        self._build_concourse()
        self._build_subway()
        self._build_bus_level()
        self._build_stairs_and_elevator()
        for floor, y in FLOOR_Y.items():
            self._spawn_crowd(floor, y)

        # ---- the randomized to-do ------------------------------------------
        if random.random() < .5:
            self.task = dict(kind='train',
                             dir=random.choice(['NORTHBOUND', 'SOUTHBOUND']))
            todo = (f'Take the {self.task["dir"]} train '
                    '(subway level, DOWN the stairs / elevator)')
        else:
            self.task = dict(kind='bus', number=random.choice([12, 47, 63]))
            todo = (f'Catch bus #{self.task["number"]} before it departs '
                    '(bus terminal, UP the stairs / elevator)')
        self.set_objective(todo)
        self.phone_text = todo
        self.phone = self._build_phone()

        self.setup_mockery(spawn_pos=(6, 0, -4))
        Text(parent=self.hud, text='TAB phone · E interact/board · elevator: E then 1/2/3',
             position=(0, -.455), origin=(0, 0), scale=.7, color=Color(.6, .6, .65, 1))

    # ------------------------------------------------------------- structures
    def _hall(self, y, w, d, wall_c, name):
        """Floor slab + walls + ceiling for one level, centered on x=0,z=0."""
        f = self.make_box((0, y - .5, 0), (w, 1, d), Color(.5, .5, .53, 1))
        f.texture = 'white_cube'
        f.texture_scale = (w // 3, d // 3)
        for pos, scale in [((0, y + 3, d / 2), (w, 6, .6)),
                           ((0, y + 3, -d / 2), (w, 6, .6)),
                           ((-w / 2, y + 3, 0), (.6, 6, d)),
                           ((w / 2, y + 3, 0), (.6, 6, d))]:
            self.make_box(pos, scale, wall_c)
        return f

    def _build_concourse(self):
        self._hall(0, 64, 44, Color(.6, .58, .55, 1), 'concourse')
        self.make_box((0, 6, 0), (64, .5, 44), Color(.35, .35, .38, 1),
                      collider=None)
        from . import world
        for px in (-20, 0, 20):                          # pillars
            for pz in (-12, 12):
                self.make_box((px, 3, pz), (1.2, 6, 1.2), Color(.55, .55, .6, 1))
        for i, (txt, col) in enumerate([('SUBWAY  (down)', Color(.3, .8, .5, 1)),
                                        ('BUS TERMINAL  (up)', Color(1, .8, .3, 1))]):
            sign = Entity(parent=self, model='quad', position=(-15 + i * 30, 4.2, 8),
                          scale=(7, 1.2), color=Color(.08, .1, .12, 1))
            sign.setLightOff()
            t = Text(parent=self, text=txt, position=(-15 + i * 30, 4.2, 7.9),
                     origin=(0, 0), scale=9, color=col)
            t.setLightOff()
        # ticket machines
        for mx in (-28, -25):
            self.make_box((mx, 1.1, -18), (1.4, 2.2, 1), Color(.2, .4, .5, 1))

    def _build_subway(self):
        y = FLOOR_Y['subway']
        L = 240                                          # ends vanish into dark
        # platform slab (walkable) with track pits either side
        p = self.make_box((0, y - .5, 0), (L, 1, 12), Color(.55, .52, .5, 1))
        p.texture = 'brick'
        p.texture_scale = (60, 3)
        for side in (-1, 1):                             # track pits + rails
            self.make_box((0, y - 1.6, side * 9), (L, .4, 6), Color(.1, .1, .12, 1),
                          collider=None)
            for rz in (side * 7.6, side * 10.4):
                r = self.make_box((0, y - 1.2, rz), (L, .12, .12),
                                  Color(.5, .5, .55, 1), collider=None)
            strip = Entity(parent=self, model='quad', rotation_x=90,
                           position=(0, y + .06, side * 5.4), scale=(L, .8),
                           color=Color(.9, .85, .2, .9))
            strip.setLightOff()
        # hall shell: walls beyond the tracks + ceiling; dim lamps every 15 m
        for side in (-1, 1):
            self.make_box((0, y + 2.5, side * 13), (L, 7, .6), Color(.3, .3, .34, 1))
        self.make_box((0, y + 5.5, 0), (L, .5, 27), Color(.2, .2, .24, 1),
                      collider=None)
        for lx in range(-int(L / 2) + 10, int(L / 2), 15):
            lamp = Entity(parent=self, model='cube', position=(lx, y + 5.1, 0),
                          scale=(1.6, .12, .8), color=Color(.85, .82, .7, 1))
            lamp.setLightOff()
        # direction boards (the deaf-accessible source of truth)
        self.boards = []
        for side, name in ((-1, 'SOUTHBOUND'), (1, 'NORTHBOUND')):
            b = Entity(parent=self, model='quad', position=(0, y + 3.4, side * 4.8),
                       rotation_y=180 if side > 0 else 0, scale=(8, 1),
                       color=Color(.05, .08, .05, 1))
            b.setLightOff()
            t = Text(parent=self, text=f'{name}', origin=(0, 0),
                     position=(0, y + 3.4, side * 4.7),
                     rotation_y=180 if side > 0 else 0, scale=8,
                     color=Color(1, .8, .25, 1))
            t.setLightOff()
            self.boards.append((name, t))
        # the two trains, parked far up the tunnels
        self.trains = {}
        for side, name in ((1, 'NORTHBOUND'), (-1, 'SOUTHBOUND')):
            tr = Entity(parent=self, position=(-L / 2 - 40, y + 1.4, side * 9))
            Entity(parent=tr, model='cube', scale=(46, 3, 3.6),
                   color=Color(.25, .4, .75, 1))
            for i in range(10):
                w = Entity(parent=tr, model='quad',
                           position=(-20 + i * 4.4, .4, -1.85 * side),
                           rotation_y=0 if side > 0 else 180,
                           scale=(2.4, 1), color=Color(.75, .85, 1, 1))
                w.setLightOff()
            self.trains[name] = dict(root=tr, state='away', timer=0, side=side)
        self.next_arrival = 12
        self.arrival_order = (['NORTHBOUND', 'SOUTHBOUND']
                              if random.random() < .5 else
                              ['SOUTHBOUND', 'NORTHBOUND'])

    def _build_bus_level(self):
        y = FLOOR_Y['bus']
        self._hall(y, 64, 40, Color(.55, .5, .45, 1), 'bus')
        self.make_box((0, y + 6, 0), (64, .5, 40), Color(.4, .42, .48, 1),
                      collider=None)
        self.buses = []
        numbers = [12, 47, 63]
        random.shuffle(numbers)
        departs = [75, 135, 200]
        for i, (num, dep) in enumerate(zip(numbers, departs)):
            self.buses.append(self._build_bus(-20 + i * 20, y, num, dep))
        # painted boarding bays beside each door, so the ramp has room to land
        for bus in self.buses:
            bay = Entity(parent=self, model='quad', rotation_x=90,
                         position=(bus['x'] - 2 - BUS_RAMP_LEN / 2, y + .02,
                                   bus['door'].z),
                         scale=(BUS_RAMP_LEN + 1, BUS_DOOR_W + .6),
                         color=Color(.25, .45, .85, .55))
            bay.setLightOff()

    def _build_bus(self, bx, y, num, dep):
        """A hollow bus: raised floor, a real door opening on the -x side,
        seats, and a wheelchair bay just inside the door. The floor sits
        BUS_FLOOR above the ground — a step a wheelchair cannot climb."""
        root = Entity(parent=self, position=(bx, y, 8))
        paint = Color(.85, .6, .15, 1)
        seat_c = Color(.25, .3, .55, 1)
        h, half_w, half_l = BUS_FLOOR, 2, 5
        top = h + 2.7
        dz, dw = BUS_DOOR_Z, BUS_DOOR_W / 2           # door center / half width
        dtop = h + 2.2

        def box(pos, scale, color, collider='box'):
            return Entity(parent=root, model='cube', position=pos, scale=scale,
                          color=color, collider=collider)

        box((0, h / 2, 0), (4, h, 10), Color(.22, .22, .24, 1))   # chassis = floor
        floor = Entity(parent=root, model='quad', rotation_x=90,
                       position=(0, h + .01, 0), scale=(3.9, 9.9),
                       color=Color(.35, .36, .4, 1))
        floor.setLightOff()
        box((half_w, (h + top) / 2, 0), (.15, top - h, 10), paint)     # right wall
        box((0, (h + top) / 2, half_l), (4, top - h, .15), paint)      # front
        box((0, (h + top) / 2, -half_l), (4, top - h, .15), paint)     # back
        box((0, top, 0), (4.1, .2, 10.1), Color(.9, .88, .82, 1))       # roof
        # left wall, split around the door opening
        rear_len = (dz - dw) + half_l
        box((-half_w, (h + top) / 2, -half_l + rear_len / 2),
            (.15, top - h, rear_len), paint)
        front_len = half_l - (dz + dw)
        box((-half_w, (h + top) / 2, half_l - front_len / 2),
            (.15, top - h, front_len), paint)
        box((-half_w, (dtop + top) / 2, dz), (.15, top - dtop, BUS_DOOR_W), paint)
        # windows, wheels, rub strip
        for wz in range(-4, 1, 2):
            for side in (-1, 1):
                w = Entity(parent=root, model='quad', position=(side * 2.09, h + 1.7, wz),
                           rotation_y=-90 * side, scale=(1.6, 1),
                           color=Color(.7, .82, .9, 1))
                w.setLightOff()
        for wx in (-1.9, 1.9):
            for wz in (-3.4, 4.3):                    # clear of the door
                Entity(parent=root, model='sphere', position=(wx, .35, wz),
                       scale=(.35, .8, .8), color=Color(.06, .06, .07, 1))
        box((0, h + .25, 0), (4.12, .18, 10.12), Color(.15, .15, .17, 1), None)
        # interior: seat rows toward the back, wheelchair bay inside the door
        for sx, rows in ((1.1, (-4, -2.6, -1.2, .2)), (-1.1, (-4, -2.6))):
            for sz in rows:
                box((sx, h + .45, sz), (1.5, .12, .7), seat_c, None)
                box((sx, h + .85, sz - .32), (1.5, .8, .1), seat_c, None)
        bay = Entity(parent=root, model='quad', rotation_x=90,
                     position=(0, h + .02, dz - .2), scale=(2.6, 2.2),
                     color=Color(.2, .4, .9, 1))
        bay.setLightOff()
        bay_sign = Text(parent=root, text='WHEELCHAIR\nSPACE', origin=(0, 0),
                        position=(1.9, h + 1.5, dz - .2), rotation_y=90, scale=6,
                        color=Color(.5, .75, 1, 1))
        bay_sign.setLightOff()
        box((0, h + 1.2, half_l - .3), (3.6, 2.4, .15), Color(.2, .2, .22, 1), None)
        lamp = Entity(parent=root, model='cube', position=(0, top - .12, 0),
                      scale=(.5, .04, 8.5), color=Color(1, .97, .85, 1))
        lamp.setLightOff()                            # lit interior through the door
        # two door leaves that slide apart when the driver opens up
        leaves = []
        for side in (-1, 1):
            leaf = Entity(parent=root, model='cube',
                          position=(-half_w, h + 1.1, dz + side * dw / 2),
                          scale=(.1, 2.2, dw), color=Color(.2, .25, .3, 1),
                          collider='box')
            leaf.closed_z = leaf.z
            leaf.open_z = dz + side * (dw * 1.5 - .05)
            leaves.append(leaf)

        num_t = Text(parent=root, text=f'#{num}', position=(-2.12, top - .45, dz),
                     rotation_y=90, origin=(0, 0), scale=10,
                     color=Color(1, 1, .5, 1))
        num_t.setLightOff()
        sign = Text(parent=self, text='', position=(bx, y + 4.6, 4),
                    origin=(0, 0), scale=8, color=Color(.5, 1, .6, 1))
        sign.setLightOff()

        # the ramp: hinged at the door sill, hidden until the driver deploys it
        hinge = Entity(parent=root, position=(-half_w - .08, h, dz))
        plate = Entity(parent=hinge, model='cube',
                       position=(-BUS_RAMP_LEN / 2, -.04, 0),
                       scale=(BUS_RAMP_LEN, .08, BUS_DOOR_W - .1),
                       color=Color(.62, .62, .66, 1), collider='box')
        Entity(parent=hinge, model='cube', position=(-BUS_RAMP_LEN + .1, .005, 0),
               scale=(.14, .02, BUS_DOOR_W - .1), color=Color(.95, .8, .1, 1))
        hinge.rotation_z = RAMP_STOWED
        hinge.enabled = False
        return dict(num=num, root=root, x=bx, departs=dep, sign=sign,
                    door=Vec3(bx - 2 - BUS_RAMP_LEN / 2 - .1, y, 8 + dz), gone=False,
                    leaves=leaves, hinge=hinge, ramp=plate, ramp_state='up',
                    hold=0.0, away=0.0)

    def _build_stairs_and_elevator(self):
        from ursina import Entity as E
        # stairs down to subway (west) and up to the bus level (east)
        self.stair_zones = []
        down = Entity(parent=self, model='cube', color=Color(.45, .45, .5, 1),
                      position=(-15, -4, 16), scale=(6, .5, 18),
                      rotation_x=28, collider='box')
        self.stair_zones.append(((-15, 16), 'down'))
        up = Entity(parent=self, model='cube', color=Color(.45, .45, .5, 1),
                    position=(15, 4, 16), scale=(6, .5, 18),
                    rotation_x=-28, collider='box')
        self.stair_zones.append(((15, 16), 'up'))
        for x, label in ((-15, 'STAIRS DOWN'), (15, 'STAIRS UP')):
            t = Text(parent=self, text=label, position=(x, 2.6, 9), origin=(0, 0),
                     scale=8, billboard=True, color=Color(.9, .9, .95, 1))
            t.setLightOff()
        # the elevator: a glass shaft at the back of every floor
        self.elev_pos = Vec3(0, 0, 18)
        for y in FLOOR_Y.values():
            self.make_box((0, y + 1.6, 20.5), (3.4, 3.2, .4), Color(.5, .6, .65, .5))
            doorframe = self.make_box((0, y + 1.6, 18.9), (3.6, 3.2, .3),
                                      Color(.6, .62, .66, 1), collider=None)
            t = Text(parent=self, text='ELEVATOR', position=(0, y + 3.5, 18.8),
                     origin=(0, 0), scale=7, billboard=True,
                     color=Color(.6, .9, 1, 1))
            t.setLightOff()
        self.elev_busy = False

    def _build_phone(self):
        phone = Entity(parent=camera.ui, enabled=False)
        Entity(parent=phone, model='quad', position=(.55, -.1), scale=(.34, .55),
               color=Color(.08, .08, .1, .97))
        Text(parent=phone, text='MAPS', position=(.44, .14), scale=.9,
             color=Color(.4, .8, 1, 1))
        Text(parent=phone, text=self.phone_text, position=(.42, .06), scale=.62,
             color=Color(.9, .95, .9, 1))
        Text(parent=phone, text='[TAB] put phone away', position=(.42, -.3),
             scale=.6, color=Color(.6, .6, .6, 1))
        return phone

    def _spawn_crowd(self, floor, y):
        area = {'concourse': (28, 18), 'subway': (100, 4.5), 'bus': (28, 14)}[floor]
        for i in range(CROWD_PER_FLOOR):
            pos = Vec3(random.uniform(-area[0], area[0]), y,
                       random.uniform(-area[1], area[1]))
            if floor == 'concourse' and pos.z > 14:
                pos.z = 10                       # keep the elevator reachable
            if floor == 'concourse' and (pos - Vec3(0, 0, -8)).length() < 4:
                pos.x += 8                       # don't spawn inside the player
            if floor == 'bus':
                # buses + boarding bays fill z > 1; movers roam +-6 m, so
                # their homes stay further back
                pos.z = min(pos.z, -6 if i % 3 == 0 else 1)
            person = CrowdPerson(parent=self, position=pos, mover=i % 3 == 0)
            person.floor = floor
            self.crowd.append(person)

    # ------------------------------------------------------------------ tick
    def tick(self):
        dt = utime.dt
        self.t += dt
        self.tick_mockery(self.t)
        self._tick_crowd()
        self._tick_trains(dt)
        self._tick_buses(dt)
        self._tick_stairs()
        self._tick_prompts()

    def player_floor(self):
        y = self.player.y
        return ('subway' if y < -4 else 'bus' if y > 4 else 'concourse')

    def _tick_crowd(self):
        p = self.player.position
        floor = self.player_floor()
        from ursina import held_keys
        moving = any(held_keys[k] for k in 'wasd')
        for person in self.crowd:
            if person.floor != floor:
                continue
            rel = person.position - p
            rel.y = 0
            d = rel.length()
            if d < .9 and moving:
                if person.bumped(self.t):
                    self.bumps += 1
                    person.position += rel.normalized() * .8
                    if self.bumps % 5 == 0:
                        self.announcer.visual(
                            f'{self.bumps} people shoved so far — the crowd '
                            'is getting hostile', 3, Color(1, .6, .5, 1))

    def _tick_trains(self, dt):
        y = FLOOR_Y['subway']
        self.next_arrival -= dt
        if self.next_arrival <= 0:
            name = self.arrival_order[0]
            self.arrival_order = self.arrival_order[1:] + [name]
            self.next_arrival = 40
            tr = self.trains[name]
            if tr['state'] == 'away':
                tr['state'] = 'arriving'
                tr['root'].x = -160
                tr['root'].animate_x(0, duration=4, curve=curve.out_quad)
                self.announcer.sound(f'PA: "{name} train now arriving."', 5)
                invoke(lambda n=name: self._doors_open(n), delay=4)
        for bname, btext in self.boards:
            tr = self.trains[bname]
            if tr['state'] == 'boarding':
                btext.text = f'{bname}  <<  BOARDING  >>'
            elif tr['state'] == 'arriving':
                btext.text = f'{bname}  arriving...'
            else:
                btext.text = f'{bname}  next train soon'

    def _doors_open(self, name):
        tr = self.trains[name]
        tr['state'] = 'boarding'
        def leave():
            if tr['state'] == 'boarding':
                tr['state'] = 'away'
                tr['root'].animate_x(160, duration=4, curve=curve.in_quad)
                invoke(setattr, tr['root'], 'x', -200, delay=5)
        invoke(leave, delay=14)

    def _tick_buses(self, dt):
        for bus in self.buses:
            if bus['gone']:
                continue
            left = bus['departs'] - self.t
            if bus['ramp_state'] != 'up':
                self._tick_ramp(bus, dt, left)
                if bus['gone']:
                    continue
            if bus['ramp_state'] == 'up' or left > 0:
                bus['sign'].text = (f'bus #{bus["num"]}  departs '
                                    f'{max(0, int(left)) // 60}:'
                                    f'{max(0, int(left)) % 60:02d}')
            else:
                bus['sign'].text = f'bus #{bus["num"]}  HOLDING for ramp'
            if left <= 0 and bus['ramp_state'] == 'up':
                bus['gone'] = True
                self._set_doors(bus, False)
                bus['root'].animate_x(bus['root'].x - 80, duration=4,
                                      curve=curve.in_quad)
                self.announcer.sound(f'*bus #{bus["num"]} pulls away*', 4)
                if self.task['kind'] == 'bus' and bus['num'] == self.task['number']:
                    self.finish('MISSED THE BUS',
                                f'Bus #{bus["num"]} left on schedule. Between the '
                                'crowd and the route,\nyou never reached the door.',
                                success=False)

    def _tick_ramp(self, bus, dt, left):
        """While the ramp is out the driver waits — up to a point. Rolling
        through the door is what actually boards you."""
        p = self.player.position
        if bus['ramp_state'] == 'down':
            local = p - bus['root'].world_position
            if (abs(local.x) < 1.85 and abs(local.z) < 4.8
                    and local.y > BUS_FLOOR - .2):
                self._board(bus)
                return
        if left <= 0:
            bus['hold'] += dt
        far = distance_xz(p, bus['door']) > 7 or self.player_floor() != 'bus'
        bus['away'] = bus['away'] + dt if far else 0
        if bus['ramp_state'] == 'down' and (bus['away'] > 4 or bus['hold'] > 25):
            self._stow_ramp(bus)
            self.announcer.visual(f'The #{bus["num"]} driver gives up waiting '
                                  'and stows the ramp.', 4, Color(1, .6, .5, 1))

    def _set_doors(self, bus, open_):
        for leaf in bus['leaves']:
            leaf.animate_z(leaf.open_z if open_ else leaf.closed_z, duration=.6)

    def _deploy_ramp(self, bus):
        bus['ramp_state'] = 'deploying'
        self._set_doors(bus, True)
        hinge = bus['hinge']
        hinge.rotation_z = RAMP_STOWED
        hinge.enabled = True
        bus['ramp'].collider = None          # no collisions mid-swing
        hinge.animate('rotation_z', RAMP_DOWN, duration=RAMP_DEPLOY_TIME - 1,
                      delay=1, curve=curve.in_out_sine)
        self.announcer.visual('Driver nods. The doors open and the ramp '
                              'unfolds — everyone behind you waits...',
                              RAMP_DEPLOY_TIME)

        def down(b=bus):
            if b['gone'] or b['ramp_state'] != 'deploying':
                return
            b['ramp_state'] = 'down'
            b['ramp'].collider = 'box'
            b['hold'] = b['away'] = 0.0
            self.announcer.visual('Ramp is down — roll up it and into the '
                                  'wheelchair space', 4, Color(.6, 1, .7, 1))
        invoke(down, delay=RAMP_DEPLOY_TIME)

    def _stow_ramp(self, bus):
        bus['ramp_state'] = 'stowing'
        bus['ramp'].collider = None
        bus['hinge'].animate('rotation_z', RAMP_STOWED, duration=2,
                             curve=curve.in_out_sine)
        self._set_doors(bus, False)

        def up(b=bus):
            b['hinge'].enabled = False
            b['ramp_state'] = 'up'
        invoke(up, delay=2.1)

    def _tick_stairs(self):
        if STATE.disability != 'wheelchair':
            return
        p = self.player.position
        for (sx, sz), kind in self.stair_zones:
            if abs(p.x - sx) < 4 and 8 < p.z < 25 and abs(p.y) < 7.5:
                if (kind == 'down' and p.x < 0) or (kind == 'up' and p.x > 0):
                    self.player.position = Vec3(p.x, FLOOR_Y[self.player_floor()], 7)
                    self.announcer.visual(
                        'Stairs. In a wheelchair the elevator is the ONLY way.',
                        3, Color(1, .6, .5, 1))

    def _tick_prompts(self):
        if self.dialogue.enabled or self.finished:
            return
        p = self.player.position
        if distance_xz(p, self.elev_pos) < 3.2:
            self.interact_hint.text = ('[1] subway   [2] concourse   [3] bus terminal'
                                       if not self.elev_busy else 'elevator moving...')
            return
        floor = self.player_floor()
        if floor == 'subway':
            for name, tr in self.trains.items():
                if tr['state'] == 'boarding' and abs(p.x) < 24 \
                        and abs(p.z - tr['side'] * 5) < 2.5:
                    self.interact_hint.text = f'[E] board the {name} train'
                    return
        if floor == 'bus':
            for bus in self.buses:
                if bus['gone'] or distance_xz(p, bus['door']) > BOARD_RADIUS:
                    continue
                if STATE.disability != 'wheelchair':
                    self.interact_hint.text = f'[E] step up into bus #{bus["num"]}'
                elif bus['ramp_state'] == 'up':
                    self.interact_hint.text = (f'bus #{bus["num"]}: the door is a '
                                               'step up.  [E] ask the driver for the ramp')
                elif bus['ramp_state'] == 'down':
                    self.interact_hint.text = 'roll up the ramp into the bus'
                else:
                    self.interact_hint.text = 'waiting for the ramp...'
                return

    # ------------------------------------------------------------------ input
    def input(self, key):
        super().input(key)
        if self.finished:
            return
        if key == 'tab':
            self.phone.enabled = not self.phone.enabled
            return
        if key in ('1', '2', '3') and distance_xz(self.player.position,
                                                  self.elev_pos) < 3.2 \
                and not self.elev_busy:
            floor = ('subway', 'concourse', 'bus')[int(key) - 1]
            self._ride_elevator(floor)
            return
        if key == 'e':
            self._try_board()

    def _ride_elevator(self, floor):
        self.elev_busy = True
        wait = 3 if STATE.disability == 'wheelchair' else 2
        self.announcer.visual('elevator on its way...', wait)
        def arrive():
            self.player.position = Vec3(0, FLOOR_Y[floor] + .1, 15)
            self.elev_busy = False
        invoke(arrive, delay=wait)

    def _try_board(self):
        p = self.player.position
        floor = self.player_floor()
        if floor == 'subway':
            for name, tr in self.trains.items():
                if tr['state'] == 'boarding' and abs(p.x) < 24 \
                        and abs(p.z - tr['side'] * 5) < 2.5:
                    if self.task['kind'] == 'train' and name == self.task['dir']:
                        self.finish('RIGHT TRAIN',
                                    f'You squeezed onto the {name} train through '
                                    f'{self.bumps} collisions worth of crowd.',
                                    success=True)
                    else:
                        why = ('that train goes the WRONG WAY'
                               if self.task['kind'] == 'train'
                               else 'your task was the BUS upstairs')
                        self.finish('WRONG TRAIN',
                                    f'The doors close. {why}.\n'
                                    'The phone map knew. The platform did not '
                                    'make it obvious.', success=False)
                    return
        if floor == 'bus':
            for bus in self.buses:
                if bus['gone'] or distance_xz(p, bus['door']) > BOARD_RADIUS:
                    continue
                if STATE.disability != 'wheelchair':
                    self._board(bus)
                elif bus['ramp_state'] == 'up':
                    self._deploy_ramp(bus)
                return

    def _board(self, bus):
        if self.finished:
            return
        self._set_doors(bus, True)
        ramp = STATE.disability == 'wheelchair'
        if self.task['kind'] == 'bus' and bus['num'] == self.task['number']:
            self.finish('RIGHT BUS',
                        f'Bus #{bus["num"]}, caught with the clock running'
                        + (' — after a ramp request\nand a driver who waited.'
                           if ramp else '.'), success=True)
        else:
            why = (f'you needed #{self.task["number"]}'
                   if self.task['kind'] == 'bus'
                   else 'your task was the TRAIN downstairs')
            self.finish('WRONG BUS',
                        f'This is the #{bus["num"]} — {why}.'
                        + ('\nAnd now the ramp has to come out all over again.'
                           if ramp else ''), success=False)


# keep the old import name working for the menu registration
TrainScenario = TransitHubScenario
