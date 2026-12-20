"""Exercise the actual contenteditable handlers and the portable build."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from build_offline import build
from render import Renderer


WHEELS = ('Alpha*-7*-.5x*.5v±.5*0g*0b=Spokes*-2*.16y±.16*2a,'
          'Beta*-8*.5x*.5v±.5*0r*0g=Twigs*-2*.1y±.1*2a')


@skipUnless(os.environ.get('VD_IMAGE_BROWSER_TEST'), 'Set VD_IMAGE_BROWSER_TEST=1 for ML tests')
class LiveML(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.renderer = Renderer().__enter__()
        cls.addClassCleanup(cls.renderer.__exit__, None, None, None)

    def setUp(self):
        self.renderer.reset()
        self.page = self.renderer.page
        self.page.set_default_timeout(15000)
        self.page.evaluate('window.issues=[]; alertDbg = s=>{if(s) issues.push(s)}')

    def edit(self, field, content, blur=False, type_keys=False):
        el = self.page.locator('#'+field+'Div')
        if type_keys:
            el.fill('')
            el.press_sequentially(content)
            self.assertEqual(el.text_content().replace('\xa0',' '), content)
        else:
            el.fill(content)
        if blur:
            el.blur()
        else:
            el.press('Enter')
        self.page.wait_for_function("!mlStatus.textContent.startsWith('ML · reading')", polling=25)
        return self.page.evaluate('mlStatus.textContent')

    def frame(self, ms):
        values = self.page.evaluate('''t=>{
            time=t; DE2B(); draw();
            return [Bdv.length,Bdv.every(Number.isFinite),issues.splice(0),gl.getError(),Bdv]
        }''', ms)
        self.assertGreater(values[0], 0)
        self.assertEqual(values[1:4], [True, [], 0])
        return values[-1]

    def test_typed_live_rules_camera_undo(self):
        p = self.page
        self.edit('G', 'Vx=.3,Vy=-.3,Vu=2,Vw=.03,VP=1.1')
        self.frame(0)
        initial = p.evaluate('[F,G]')
        self.assertIn('native recipe', self.edit('F', 'ML_a windmill with seven sails', type_keys=True))
        windmill = p.evaluate('F')
        self.assertEqual(p.evaluate('G'), initial[1])
        self.assertIn('Rotor*-7', windmill)
        frame = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in frame[0::4]+frame[1::4]), .851)
        self.assertIn('rotate Rotor', self.edit('G','Vx=.3,ML_rotate the sails every 6 seconds,Vu=2',blur=True))
        self.assertEqual(p.evaluate('F'), windmill)
        self.assertEqual(p.evaluate('G.join(",")'),'Vx=.3,go=1,Rotor.v=.5+(time∞6000)/6000,Vu=2')
        self.assertNotEqual(self.frame(0), self.frame(1250))
        p.locator('#GDiv').press('Control+z')
        self.assertEqual(p.evaluate('[F,G]'), [windmill,initial[1]])
        p.locator('#mlUndo').click()
        self.assertEqual(p.evaluate('[F,G]'), initial)

    def test_wireframe_parts_and_turntable(self):
        p = self.page
        old_g = p.evaluate('G')
        self.assertIn('wireframe · chair', self.edit(
            'F', 'ML_a 3D wireframe chair with armrests and back slats', type_keys=True))
        self.assertEqual(p.evaluate('G'), old_g)
        states = p.evaluate("""async () => {
            const results=[];
            for(const t of ['3D chair without armrests','chair with armrests',
                'wireframe chair with back slats but without armrests',
                '3D chair with both back slats and armrests']){
                const a=await VDModel.fromText(t);
                results.push([a.mask,a.fBytes===new TextEncoder().encode(a.F).length]);
            }
            return results;
        }""")
        self.assertEqual(states, [[i,True] for i in range(4)])
        before = p.evaluate('F')
        first = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in first[0::4]+first[1::4]), .851)
        self.edit('G', 'ML_rotate the whole scene in 3D every eight seconds')
        self.assertIn('Vw=', p.evaluate('G.join(",")'))
        self.assertNotEqual(self.frame(0), self.frame(1900))
        self.assertEqual(p.evaluate('F'), before)
        self.edit('G', 'Vx=.05,Vw=-.14,Vo=.08,Vu=2')
        self.frame(0)
        old_g = p.evaluate('G')
        self.assertIn('wireframe · teapot', self.edit('F', 'ML_3D teapot with handle and lid'))
        self.assertEqual(p.evaluate('G'), old_g)
        posed = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in posed[0::4]+posed[1::4]), .851)

    def test_outline_parts_and_rib_count(self):
        p = self.page
        old_g = p.evaluate('G')
        self.assertIn('outline · dining chair', self.edit(
            'F', 'ML_outline spindle chair on sled runners', type_keys=True))
        self.assertEqual(p.evaluate('G'), old_g)
        frame = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in frame[0::4]+frame[1::4]), .851)
        rows = p.evaluate('''async () => {
            const out=[];
            for(const t of ['spindle chair on sled runners','spindle chair on straight legs',
                    'ladder back chair on sled runners','hourglass vase with six ribs',
                    'hourglass vase with 8 ribs','hourglass vase with twelve ribs']){
                const r=await VDModel.fromText('outline '+t);
                out.push([r.a,r.b,r.n,r.F]);
            }
            return out;
        }''')
        self.assertEqual([r[:2] for r in rows[:3]], [[1,1],[1,0],[0,1]])
        self.assertEqual([r[2] for r in rows[3:]], [6,8,12])
        self.assertEqual(len(set(r[3] for r in rows)), 6)
        self.edit('F', 'ML_outline hourglass vase with 8 ribs')
        before = p.evaluate('F')
        self.assertEqual(p.evaluate('G'), old_g)
        self.assertIn('6, 8 or 12', self.edit('F','ML_outline vase with 999 ribs'))
        self.assertEqual(p.evaluate('F'), before)
        self.edit('F', 'ML_outline hourglass vase with 8 ribs')
        self.edit('G', 'ML_rotate the whole scene in 3D every 8 seconds')
        self.assertNotEqual(self.frame(0), self.frame(1800))
        self.assertEqual(p.evaluate('F'), before)

    def test_outline_interchangeable_parts(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · teapot', self.edit(
            'F', 'ML_outline teapot with straight spout and overhead handle 22x25', type_keys=True))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        self.assertIn('outline · birdhouse', self.edit(
            'F', 'ML_outline birdhouse with perch and gable roof 30x25'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        meta = self.page.evaluate('''async () => {
            const out = [];
            for (const q of ['kennel with a barrel roof and nameplate 29x24',
                    'farm building with triangular roof and loft hatch 27x23',
                    'water pitcher with a flared spout and side grip 24x22']) {
                const r = await VDModel.fromText('outline '+q);
                out.push([r.name,r.width,r.height??r.depth,r.component,r.variant]);
            }
            return out;
        }''')
        self.assertEqual(meta, [['doghouse',29,24,1,0],['barn',27,23,0,0],['ewer',24,22,2,1]])

    def test_outline_oval_lamps(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · table lamp', self.edit(
            'F', 'ML_outline table lamp with a dome shade and tripod 30x16'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        info = self.page.evaluate("""async () => {
            const results = [];
            for (const q of ['wall sconce with schoolhouse shade and round plate 27x18',
                    'hanging lamp with a tapered shade and two wires 33x14']) {
                const scene = await VDModel.fromText('outline '+q);
                results.push([scene.name, scene.width, scene.depth, scene.component, scene.variant]);
            }
            return results;
        }""")
        self.assertEqual(info, [['wall sconce',27,18,2,0],['pendant light',33,14,1,1]])

    def test_outline_fixed_rotation_and_depth(self):
        # Both halves of a mirrored contour repeat front to back.
        err = self.page.evaluate("""() => {
            const F='P*-2*-3z±6=K*-2*4x±2*y±2*2a,'+
                'P*-2*-3z±6*.5w=K*-2*4x±2*y±2*2a,'+
                'P*-2*u±-2*o±.5*3z±1*a=K*-2*4x±2*y±2,'+
                'P*.125v=K*-2*3y±3*2a';
            const view={Vx:0,Vy:0,Vz:0,Vv:0,Vw:0,Vo:0,Vu:1,Vzu:1,VP:1,SW:412,SH:400};
            function centered(points){
                const center=[0,1,2].map(i=>{
                    const a=points.map(p=>p[i]);
                    return (Math.max(...a)+Math.min(...a))/2;
                });
                const shifted=points.map(p=>p.map((v,i)=>v-center[i]));
                const scale=Math.max(...shifted.map(p=>Math.hypot(...p)));
                return shifted.flatMap(p=>p.map(v=>v/scale));
            }
            const ref=centered(VDForm.sample(VDForm.parse(F)).map(([x,y,z])=>{
                const a=.08*2*Math.PI,b=.048*2*Math.PI,t=z*Math.cos(b)+y*Math.sin(b);
                return [x*Math.cos(a)+t*Math.sin(a),y*Math.cos(b)-z*Math.sin(b),
                    t*Math.cos(a)-x*Math.sin(a)];
            }));
            const fitted=VDForm.fit({F,G:'',wire:true},view);
            const got=centered(VDForm.sample(VDForm.parse(fitted)));
            return ref.length===got.length?Math.max(...ref.map((v,i)=>Math.abs(v-got[i]))):1;
        }""")
        self.assertLess(err, 1e-5)

    def test_outline_rail_and_bottom_language(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · steam engine', self.edit(
            'F', 'ML_outline steam locomotive with arched roof and twin chimneys 40x15'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        values = self.page.evaluate("""async () => {
            const ask = async q => (await VDModel.fromText('outline '+q)).F;
            const cab = 'steam locomotive with arched roof and twin chimneys ';
            const boat = 'kayak with a rounded bow and cargo hatch 20x7 ';
            return Promise.all([cab+'40x15',cab+'40 long by 15 deep',cab+'40x18',
                boat,boat+'deep vee',boat+'no flat bottom please. Go for a deep V.'].map(ask));
        }""")
        self.assertEqual(values[0], values[1])
        self.assertNotEqual(values[0], values[2])
        self.assertNotEqual(values[3], values[4])
        self.assertEqual(values[4], values[5])

    def test_everyday_colors_and_combinations(self):
        g = self.page.evaluate('G')
        names = ['apple', 'pear', 'lemon', 'strawberry', 'tomato', 'eggplant',
                 'carrot', 'onion', 'vase', 'water bottle', 'mug', 'wine glass']
        self.assertIn('outline · lamp',self.edit('F','ML_outline_round_table_lamp'))
        names.extend(['candle', 'birthday cake', 'pumpkin', 'pineapple', 'acorn', 'flower pot', 'table lamp', 'soup bowl', 'saucepan', 'kettle', 'ice cream cone', 'salt shaker'])
        for name in names:
            status = self.edit('F', 'ML_red_' + name.replace(' ', '_'))
            self.assertIn('wireframe · ' + name, status)
            self.frame(0)
            self.assertTrue(self.page.evaluate(
                "/t(?:±[^=]+)?=/.test(F) && Bdc.every((v,i)=>i%4===3||v===Number(i%4===0))"))
        for key in ['fan', 'scooter', 'train', 'bicycle', 'butterfly', 'airship', 'sea_kayak']:
            self.assertIn('F bytes', self.edit('F', 'ML_blue_' + key))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||v===Number(i%4===2))'))
        settings = self.page.evaluate("""async()=>{
            const examples=await VDModel.everydayObjects();
            return Promise.all(examples.map(async t=>(await VDModel.fromText(t)).settings));
        }""")
        twists=['surfboard','kayak','electric guitar','table tennis bat','tropical fish','squid']
        for name in twists:
            self.assertIn('wireframe · ' + name, self.edit('F','ML_red_'+name.replace(' ','_')))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||v===Number(i%4===0))'))
        fluted=['melon', 'cupcake', 'lampshade', 'umbrella', 'jellyfish', 'cocktail glass']
        for name in fluted:
            self.assertIn('wireframe · ' + name, self.edit('F','ML_red_'+name.replace(' ','_')))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||v===Number(i%4===0))'))
        curved=['banana', 'chili pepper', 'walking cane', 'cucumber', 'saxophone', 'hunting horn']
        for name in curved:
            self.assertIn('wireframe · ' + name, self.edit('F','ML_red_'+name.replace(' ','_')))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||Math.fround(v)===Number(i%4===0))'))
        uneven=['computer mouse', 'clothes iron', 'running shoe', 'baseball cap', 'bike helmet', 'mitten']
        for name in uneven:
            self.assertIn('wireframe · ' + name, self.edit('F','ML_red_'+name.replace(' ','_')))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||Math.fround(v)===Number(i%4===0))'))
        new_forms=['computer mouse', 'clothes iron', 'running shoe', 'baseball cap', 'bike helmet', 'mitten', 'kettle', 'mug', 'saucepan', 'soup bowl', 'apple', 'pear', 'flower pot', 'candle', 'surfboard', 'electric guitar', 'table tennis bat', 'squid', 'melon', 'cupcake', 'lampshade', 'umbrella', 'jellyfish', 'cocktail glass']
        new_forms+=['lemon', 'strawberry', 'tomato', 'eggplant', 'carrot', 'onion', 'vase', 'water bottle', 'wine glass', 'birthday cake', 'pumpkin', 'pineapple', 'acorn', 'table lamp', 'ice cream cone', 'salt shaker']
        self.assertEqual(len(settings), 60+2*len(new_forms)+2*len(names)+2*len(fluted)+2*len(curved)+4*len(uneven))
        self.assertEqual({tuple(s) for s in settings},
                         {(name,a,1-a,78) for name in names for a in range(2)} |
                         {(name,a,1-a,54,2*a-1) for name in twists for a in range(2)} |
                         {(name,a,1-a,20,7) for name in fluted for a in range(2)} |
                         {(name,a,1-a,54,2*a-1) for name in curved for a in range(2)} |
                         {(name,a,1-a,64,1,1) for name in uneven for a in range(2)} |
                         {(name,a,1-a,60,1,1) for name in uneven for a in range(2)} |
                         {(name,a,1-a,78) for name in new_forms for a in range(2)})
        self.assertEqual(g, self.page.evaluate('G'))

    def test_horizontal_instruments(self):
        before=self.page.evaluate('G.join(",")')
        for instrument in ['violin','electric bass','banjo']:
            for surface,n in [('smooth',16),('faceted',8)]:
                prompt='ML_blue_'+surface+'_'+instrument.replace(' ','_')
                self.assertIn('wireframe · '+instrument,self.edit('F',prompt))
                self.frame(0)
                f=self.page.evaluate('F')
                self.assertIn('Shell',f)
                self.assertIn('R*-'+str(n)+'*',f)
                self.assertEqual(before,self.page.evaluate('G.join(",")'))

    def test_string_instruments(self):
        g=self.page.evaluate('G.join(",")')
        for name,part in [('violin','Pegbox'),('banjo','Peghead'),('electric bass','Stock')]:
            msg=self.edit('F','ML_red_'+name.replace(' ','_'))
            self.assertIn('wireframe · '+name,msg)
            self.assertIn(part,self.page.evaluate('F'))
            self.frame(0)
        shapes=[]
        for profile in ['flat','arched']:
            prompt='ML_outline_'+profile+'_angular_violin_with_scroll_at_110_percent_depth'
            self.assertIn('wireframe · violin',self.edit('F',prompt))
            self.frame(0)
            shapes.append(self.page.evaluate('F'))
            self.assertIn('RibL',shapes[-1])
            self.assertIn('RibR',shapes[-1])
            self.assertEqual(g,self.page.evaluate('G.join(",")'))
        self.assertNotEqual(*shapes)

    def test_interchangeable_handles(self):
        before=self.page.evaluate('G.join(",")')
        shapes=[]
        for sign in ['left','right']:
            text='ML_outline_hammer_with_split_claw_and_bowed_handle_twisted_30_degrees_'+sign
            self.assertIn('wireframe · hammer',self.edit('F',text))
            self.frame(0)
            f=self.page.evaluate('F')
            self.assertIn('ClawEdges',f)
            self.assertIn('BandA',f)
            self.assertEqual(self.page.evaluate('G.join(",")'),before)
            shapes.append(f)
        self.assertNotEqual(*shapes)
        self.assertIn('wireframe · pickaxe',self.edit('F','ML_red_hooked_grip_with_chisel_tip'))
        self.frame(0)
        self.assertIn('ChiselEdges',self.page.evaluate('F'))

    def test_hand_tools(self):
        before=self.page.evaluate('G.join(",")')
        for name,part,group in [('hammer','square_peen','PeenEdges'),('hatchet','broad_blade','BladeEdges'),('pickaxe','chisel_tip','ChiselEdges')]:
            self.assertIn('wireframe · '+name,self.edit('F','ML_red_'+name))
            self.frame(0)
            self.assertIn('wireframe · '+name,self.edit('F','ML_outline_twisted_'+name+'_with_'+part))
            self.frame(0)
            self.assertIn(group,self.page.evaluate('F'))
            self.assertEqual(self.page.evaluate('G.join(",")'),before)

    def test_cross_sections(self):
        before=self.page.evaluate('G.join(",")')
        for name in ['glider','submarine','shark']:
            self.assertIn('wireframe · '+name,self.edit('F','ML_red_'+name))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||v===Number(i%4===0))'))
            self.assertIn('wireframe · '+name,self.edit('F','ML_outline_twisted_'+name+'_at_80_percent_height'))
            self.frame(0)
            self.assertIn('BandA',self.page.evaluate('F'))
            self.assertEqual(self.page.evaluate('G.join(",")'),before)

        for name,part,group in [('glider','straight_wings','WingKeys'),('submarine','radar_mast','AerialKeys'),('shark','crescent_tail','FlukeKeys')]:
            self.assertIn('wireframe · '+name,self.edit('F','ML_outline_'+name+'_with_'+part))
            self.frame(0)
            self.assertIn(group,self.page.evaluate('F'))
            self.assertEqual(self.page.evaluate('G.join(",")'),before)

    def test_separate_shells(self):
        before=self.page.evaluate('G.join(",")')
        for text in ['faceted_base_and_oval_lid','oval_lid_on_a_faceted_tray','oval_base_and_faceted_cover']:
            query='ML_outline_red_laptop_with_'+text+'_and_a_trackpad'
            self.assertIn('wireframe · laptop',self.edit('F',query))
            self.frame(0)
            body,lid=self.page.evaluate("F.split(',').slice(0,2)")
            self.assertIn('Lip*-24' if text.startswith('oval_base') else 'Lip*-8',body)
            self.assertIn('Lip*-8' if text.startswith('oval_base') else 'Lip*-24',lid)
            self.assertEqual(self.page.evaluate('G.join(",")'),before)
        self.assertIn('44 to 114',self.edit('F','ML_laptop_faceted_base_and_oval_lid_116_degrees'))

    def test_hinged_profiles(self):
        before=self.page.evaluate('G.join(",")')
        for text,part in [('outline_slim_laptop_with_pointing_stick_open_64_degrees','Pointer'),
                          ('outline_blue_console_record_player_with_vinyl_record_93_degrees','Record'),
                          ('classic_waffle_maker_with_grip_handle_64_degrees','Grip'),
                          ('outline_cabin_suitcase_with_clothes_pocket_open_93_degrees','Pocket')]:
            self.assertIn('F bytes', self.edit('F','ML_'+text))
            self.assertIn(part, self.page.evaluate('F'))
            self.assertEqual(self.page.evaluate('G.join(",")'), before)
            self.frame(0)
        for name in ['record player','compact mirror','laptop','suitcase','jewelry box','waffle maker']:
            query='ML_outline_red_'+name.replace(' ','_')
            self.assertIn('wireframe · '+name,self.edit('F',query))
            self.frame(0)
            self.assertTrue(self.page.evaluate('Bdc.every((v,i)=>i%4===3||v===Number(i%4===0))'))
        for angle in ['170','-64','4.64']:
            self.assertIn('39 to 117',self.edit('F','ML_outline_laptop_open_'+angle+'_degrees'))

    def test_named_profiles_from_different_angles(self):
        for text,part in [('nantes_carrot_with_leafy_stem','BudKeys'),
                          ('outline_blue_reading_table_lamp_with_cone_shade','Spider'),
                          ('trail_running_shoe_with_lace_bow','Crown'),
                          ('outline_blue_vertical_computer_mouse','Sides'),
                          ('red_espresso_mug_with_square_handle','Handle'),
                          ('mushroom_umbrella_with_knob','UmbrellaKeys')]:
            self.assertIn('F bytes',self.edit('F','ML_'+text))
            self.frame(0)
            code=self.page.evaluate('F')
            self.assertIn(part,code)
            self.assertNotRegex(code,r'(?:^|[,=+])[PKQ](?=[*,=+]|$)')

    def test_multiview_variant_prompts(self):
        for name,part in [('drum_birthday_cake_with_one_candle','BirthdayCake'),('red_russet_apple','Apple'),('latte_mug','Mug'),('outline_camp_kettle','Kettle')]:
            self.assertIn('F bytes',self.edit('F','ML_'+name))
            self.frame(0)
            code=self.page.evaluate('F')
            self.assertIn(part+'Keys',code)
            self.assertIn('Sides',code)
            self.assertIn('Depth',code)
            self.assertIn('t±2',code)
            self.assertNotRegex(code,r'(?:^|[,=+])[PKQ](?=[*,=+]|$)')

    def test_generated_part_names(self):
        for text,parts in [('red_apple',['Apple','Stem','Leaf']),('blue_running_shoe',['Sole','Collar','Laces']),
                           ('clothes_iron',['Sole','Grip']),('bike_helmet',['Vents','Rim']),
                           ('red_mug',['Handle']),('red_kettle',['Handle','Spout'])]:
            self.assertIn('F bytes',self.edit('F','ML_'+text))
            self.frame(0)
            code=self.page.evaluate('F')
            for name in parts:self.assertIn(name,code)
            self.assertNotRegex(code,r'(?:^|[,=+])[PKQ](?=[*,=+]|$)')
        self.assertTrue(self.page.evaluate("""async()=>{
            const a=await VDModel.fromText('red apple'),r=await VDModel.fromText('red apple',{names:false});
            const points=x=>JSON.stringify(VDForm.sample(VDForm.parse(x.F)));
            return a.F!==r.F && points(a)===points(r) && a.D.includes(';F:'+a.F+';') &&
                   a.F===a.f && a.fBytes===new TextEncoder().encode(a.F).length;
        }"""))

    def test_part_name_and_tint(self):
        untinted, after, tinted, green = self.page.evaluate("""async()=>{
            const f=async q=>(await VDModel.fromText(q)).F;
            return [await f('lime wedge on a seven ribbed tulip cocktail glass'),
                    await f('tulip cocktail glass with seven ribs and lime wedge'),
                    await f('red tulip cocktail glass with seven ribs and lime wedge'),
                    await f('lime tulip cocktail glass with seven ribs and lime wedge')];
        }""")
        self.assertEqual(untinted, after)
        self.assertEqual(tinted, after.replace('=', '*0g*0b='))
        self.assertEqual(green, after.replace('=', '*.5r*0b='))

    def test_terse_outlines(self):
        g = self.page.evaluate('G')
        for color,name,channel in [('blue','narwhal',2),('green','airship',1),('red','hummingbird',0)]:
            self.assertIn('outline · '+name,self.edit('F','ML_'+color+'_'+name,type_keys=True))
            self.frame(0)
            self.assertTrue(self.page.evaluate('c=>Bdc.every((v,i)=>i%4===3||v===Number(i%4===c))',channel))
            self.assertEqual(g,self.page.evaluate('G'))
    def test_asymmetric_outlines(self):
        g=self.page.evaluate('G')
        outputs=set()
        for subject in ['airship with passenger cabin','narwhal with twin tusks','hummingbird with diving wings']:
            for twist in ['clockwise','reverse','alternating']:
                q='ML_outline '+subject+' high crown and '+twist+' twist 38x12 bend 5 girth 6'
                self.assertIn('outline ·',self.edit('F',q))
                self.frame(0)
                outputs.add(self.page.evaluate('F'))
                self.assertEqual(self.page.evaluate('G'),g)
        self.assertEqual(len(outputs),9)

    def test_outline_tilt(self):
        g = self.page.evaluate('G')
        outputs = set()
        for profile in ['oval ribs', 'octagonal ribs', 'diamond ribs']:
            for tilt in ['forward lean', 'backward lean', 'fanned ribs']:
                text = 'ML_outline shrimp with walking legs, ' + profile + ' and ' + tilt + ' 38x12 bend 5 girth 6'
                self.assertIn('outline ·', self.edit('F', text))
                self.frame(0)
                outputs.add(self.page.evaluate('F'))
                self.assertEqual(g, self.page.evaluate('G'))
        self.assertEqual(len(outputs), 9)

    def test_outline_curved_bodies(self):
        g = self.page.evaluate('G')
        outputs = set()
        for text in ['banana with closed peel and full belly', 'chili pepper with loop stem and wave body',
                     'shrimp with fan tail and even body on a hooked spine',
                     'shrimp with fan tail and even body on a wave spine']:
            self.assertIn('outline ·', self.edit('F', 'ML_outline ' + text + ' 38x12 bend 5 girth 6'))
            self.frame(0)
            outputs.add(self.page.evaluate('F'))
            self.assertEqual(g, self.page.evaluate('G'))
        self.assertEqual(len(outputs), 4)

    def test_outline_lift(self):
        g = self.page.evaluate('G')
        phrase = 'ML_outline bird feeder with dome roof and hourglass body 23x16 top 5 base 6 lift {}'
        self.assertIn('outline ·', self.edit('F', phrase.format(0)))
        before = self.page.evaluate('F')
        self.frame(0)
        self.assertIn('outline ·', self.edit('F', phrase.format(2)))
        self.frame(0)
        self.assertNotEqual(before, self.page.evaluate('F'))
        self.assertEqual(g, self.page.evaluate('G'))

    def test_outline_sky_blend(self):
        g = self.page.evaluate('G')
        phrase = 'ML_outline model rocket with swept fins, flared skirt, {} middle and round crown 23x16 top 5 base 6'
        self.assertIn('outline ·', self.edit('F', phrase.format('straight')))
        before = self.page.evaluate('F')
        self.frame(0)
        self.assertIn('outline ·', self.edit('F', phrase.format('narrow')))
        self.frame(0)
        self.assertNotEqual(before, self.page.evaluate('F'))
        self.assertEqual(g, self.page.evaluate('G'))

    def test_outline_skyline(self):
        g = self.page.evaluate('G')
        for text in ['model rocket with delta fins and lower flare', 'bird feeder with circular perch and column body',
                     'church bell with arched yoke and bulb body']:
            self.assertIn('outline ·', self.edit('F', 'ML_outline ' + text + ' 24x16 top 4 base 7'))
            self.frame(0)
        text = 'amphora with high handles 23x16 taper 5 foot 65 waist 82 shoulder 91 neck 53'
        self.assertIn('outline ·', self.edit('F', 'ML_outline ' + text))
        before = self.page.evaluate('F')
        self.assertIn('outline ·', self.edit('F', 'ML_outline compact ' + text))
        self.assertNotEqual(before, self.page.evaluate('F'))
        self.frame(0)
        self.assertEqual(g, self.page.evaluate('G'))

    def test_outline_mixing(self):
        g = self.page.evaluate('G')
        phrase = 'ML_outline milk churn with swing handle, rounded foot, {} middle and broad collar 23x16 top 5 base 6'
        self.assertIn('outline ·', self.edit('F', phrase.format('sloping')))
        before = self.page.evaluate('F')
        self.frame(0)
        self.assertIn('outline ·', self.edit('F', phrase.format('pinched')))
        self.frame(0)
        self.assertNotEqual(before, self.page.evaluate('F'))
        self.assertEqual(g, self.page.evaluate('G'))

    def test_outline_sections(self):
        g = self.page.evaluate('G')
        for prompt in ['perfume bottle with atomizer and fluted waist 21x15 top 4 base 7',
                       'milk churn with swing handle and bell body 24x16 base 6 top 5',
                       'hurricane lamp with pointed guard and high shoulders 24x16 top 6 base 5',
                       'amphora with high handles 23x16 taper 5 foot 63 waist 39 shoulder 58 neck 42']:
            self.assertIn('outline ·', self.edit('F', 'ML_outline ' + prompt))
            self.frame(0)
            self.assertEqual(g, self.page.evaluate('G'))
        self.assertIn('Specify foot', self.edit('F', 'ML_outline amphora with low handles 24x16 taper 5 foot 56'))

    def test_outline_taper(self):
        g = self.page.evaluate('G')
        for subject in ['hot air balloon with square basket', 'amphora with high handles',
                        'spinning top with loop grip']:
            prompt = 'ML_outline ' + subject + ' and pear profile 24x16 taper '
            self.assertIn('outline ·', self.edit('F', prompt + '4'))
            before = self.page.evaluate('F')
            self.assertIn('A→F', before)
            self.frame(0)
            self.assertIn('outline ·', self.edit('F', prompt + '7'))
            self.assertNotEqual(before, self.page.evaluate('F'))
            self.assertEqual(g, self.page.evaluate('G'))
        self.assertIn('taper 3 to 7', self.edit('F', prompt + '8'))

    def test_outline_wing_rise(self):
        g = self.page.evaluate('G')
        self.assertIn('outline · flying fish', self.edit(
            'F', 'ML_outline flying fish with split tail and swept wings 24x32 rise 5'))
        self.assertIn('A→E.F→J', self.page.evaluate('F'))
        self.frame(0)
        self.assertIn('outline · flying fish', self.edit(
            'F', 'ML_outline flying fish with long wings and fan tail 23x7 bend 3'))
        self.assertNotIn('A→E.F→J', self.page.evaluate('F'))
        self.assertEqual(g, self.page.evaluate('G'))
        self.frame(0)

    def test_outline_native_sections(self):
        g = self.page.evaluate('G')
        self.assertIn('outline · sea turtle', self.edit(
            'F', 'ML_outline sea turtle with long flippers and oval shell 21x15 rise 4'))
        self.assertEqual(g, self.page.evaluate('G'))
        self.assertIn('.6t', self.page.evaluate('F'))
        self.frame(0)
        self.assertIn('rise 3 to 7', self.edit(
            'F', 'ML_outline sea turtle with long flippers and oval shell 21x15 rise 9'))

    def test_outline_nose_extension(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · passenger airship', self.edit(
            'F', 'ML_outline passenger airship with twin gondolas and conical nose 33x12 extension 5'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        forms = self.page.evaluate("""async () => Promise.all([2, 5, 8].map(async n =>
             (await VDModel.fromText('outline cargo jet with swept wings and blunt nose 33x12 extension '+n)).F))""")
        self.assertEqual(len(set(forms)), 3)

    def test_outline_bent_spine(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · reef shark', self.edit(
            'F', 'ML_outline reef shark with swept dorsal and crescent tail 23x7 bend 3'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        outputs = self.page.evaluate("""async () => {
            const values = [];
            for (const n of [2, 5, 8]) {
                const scene = await VDModel.fromText('outline swordfish with sail fin and forked tail 26x9 bend '+n);
                values.push([scene.bend, scene.F]);
            }
            return values;
        }""")
        self.assertEqual([r[0] for r in outputs], [2, 5, 8])
        self.assertEqual(len(set(r[1] for r in outputs)), 3)

    def test_outline_corner_transfer(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · desktop printer', self.edit(
            'F', 'ML_outline desktop printer with paper feeder and double bevel 23x17 corner diameter 3'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        forms = self.page.evaluate("""async () => {
            const base = 'outline rolling suitcase with pinched waist and side handle 23x17 squareness 3';
            const ask = async q => (await VDModel.fromText(q)).F;
            return Promise.all([base,base+' with flat sides and curved corners',
                ...[2,5,8].map(n=>'outline portable radio with carry handle and inset plinth 26x14 corner diameter '+n)
            ].map(ask));
        }""")
        self.assertTrue(all(forms))
        self.assertEqual(len(set(forms)), 5)

    def test_outline_squareness(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · rolling suitcase', self.edit(
            'F', 'ML_outline rolling suitcase with pinched waist and side handle 23x17 squareness 3'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        values = self.page.evaluate("""async () => {
            const ask = async n => (await VDModel.fromText(
                'outline hiking backpack with narrow shoulders and buckle flap 26x14 squareness '+n)).F;
            return Promise.all([2,3,5,8].map(ask));
        }""")
        self.assertTrue(all(values))
        self.assertEqual(len(set(values)), 4)

    def test_outline_transit_spacing(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · electric locomotive', self.edit(
            'F', 'ML_outline electric locomotive with 6 vents, paired pantographs and a barrel roof 37x14'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        values = self.page.evaluate("""async () => {
            const ask = async n => (await VDModel.fromText(
                'outline gallery car with double deck, monitor roof, '+n+' window bays 41x17')).F;
            return Promise.all([3,4,6,8].map(ask));
        }""")
        self.assertEqual(len(set(values)), 4)
        for count, program in zip([3,4,6,8], values):
            self.assertRegex(program, r'(?:^|,)[A-Za-z]+[0-9]*\*-' + str(count) + r'\*')
        self.assertIn('3–8 outlets', self.edit(
            'F', 'ML_outline covered hopper with 10 outlets, end ladder and gable roof 40x15'))

    def test_outline_hull_section(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · sea kayak', self.edit(
            'F', 'ML_outline deep vee kayak with a rounded bow and cargo hatch 20x7'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        shapes = self.page.evaluate("""async () => {
            const results=[];
            for (const prefix of ['', 'flat bottom ', 'deep vee ', 'keeled ', 'V bottom ']) {
                const s=await VDModel.fromText('outline '+prefix+'canoe with sharp prow and center yoke 18x6');
                results.push(s.F);
            }
            return results;
        }""")
        self.assertEqual(shapes[0], shapes[1])
        self.assertNotEqual(shapes[1], shapes[2])
        self.assertEqual(shapes[2:], [shapes[2]]*3)

    def test_outline_boat_contrast(self):
        results = self.page.evaluate("""async () => {
            const out = [];
            for (const q of ['20x5 kayak, round at the nose. No straps please, I want a hatch.',
                             'Keep the straps instead of a hatch. Kayak with a rounded bow, 23x9.',
                             'I want a flat front on my 23x9 rowboat. Lose the motor but keep the bench.']) {
                const shape = await VDModel.fromText('outline '+q);
                out.push([shape.name, shape.variant, shape.component]);
            }
            return out;
        }""")
        self.assertEqual(results, [['sea kayak', 1, 1], ['sea kayak', 0, 1], ['skiff', 0, 2]])

    def test_outline_boat_decks(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · sea kayak', self.edit(
            'F', 'ML_outline kayak with a cargo hatch and rounded bow 20x7'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        rows = self.page.evaluate("""async () => {
            const rows = [];
            for (const q of ['rowboat with center bench and flat front 21x6',
                             'skiff with stern engine and sharp prow 21x6',
                             'canoe with center yoke and round nose 22x8']) {
                const r = await VDModel.fromText('outline ' + q);
                rows.push([r.name, r.component, r.variant, r.width, r.depth]);
            }
            return rows;
        }""")
        self.assertEqual(rows, [['skiff',2,0,21,6],['skiff',0,1,21,6],['canoe',1,1,22,8]])

    def test_outline_carved_instruments(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · acoustic guitar', self.edit(
            'F', 'ML_outline carved guitar with a pinched waist and square headstock 20x7'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        forms = self.page.evaluate("""async () => {
            const results = [];
            for (const prefix of ['', 'flat back ', 'carved ', 'bowl back ', 'arched back ']) {
                const shape = await VDModel.fromText('outline '+prefix+'mandolin with teardrop and flat peghead 22x6');
                results.push(shape.F);
            }
            return results;
        }""")
        self.assertEqual(forms[0], forms[1])
        self.assertNotEqual(forms[1], forms[2])
        self.assertEqual(forms[2:], [forms[2]]*3)

    def test_outline_string_bodies(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · acoustic guitar', self.edit(
            'F', 'ML_outline acoustic guitar with pinched waist and square headstock 20x7'))
        self.assertEqual(self.page.evaluate('G'), before)
        self.frame(0)
        info = self.page.evaluate("""async () => {
            const results = [];
            for (const q of ['ukulele with rounded body and pointed headstock 18x8',
                    'mandolin with teardrop and flat peghead 22x6']) {
                const scene = await VDModel.fromText('outline '+q);
                results.push([scene.name, scene.width, scene.depth, scene.component, scene.variant]);
            }
            return results;
        }""")
        self.assertEqual(info, [['ukulele',18,8,1,1],['mandolin',22,6,2,0]])

    def test_outline_depth_and_corner_profile(self):
        before = self.page.evaluate('G')
        self.assertIn('outline · travel trailer', self.edit(
            'F', 'ML_outline travel trailer with right door 36x26x22 radius 4', type_keys=True))
        self.assertEqual(self.page.evaluate('G'), before)
        initial = self.page.evaluate('F')
        self.assertIn('depth from 16 to 28', self.edit(
            'F', 'ML_outline caravan 36x26x99 radius 4'))
        self.assertEqual(self.page.evaluate('F'), initial)
        cases = self.page.evaluate('''async () => {
            const rows = [];
            for (const prompt of ['travel trailer with left door 36x26x22 radius 4',
                'caravan with right door 36x26x22 radius 4',
                'caravan with right door 36x26x24 radius 4',
                'caravan with right door 36x26x24 radius 6',
                'square glass table with crossed legs width 30 bevel 4']) {
                const r = await VDModel.fromText('outline '+prompt);
                rows.push([r.width,r.height,r.depth,r.radius,r.variant,r.F]);
            }
            return rows;
        }''')
        self.assertEqual(len(set(row[-1] for row in cases)), 5)
        self.assertEqual([row[:-1] for row in cases],
                         [[36,26,22,4,0],[36,26,22,4,1],[36,26,24,4,1],
                          [36,26,24,6,1],[30,21,30,4,1]])

    def test_outline_dimensions_and_ownership(self):
        p = self.page
        initial = p.evaluate('G')
        self.assertIn('outline · arched chair', self.edit(
            'F', 'ML_outline arched chair with cushion 20x40', type_keys=True))
        self.assertEqual(p.evaluate('G'), initial)
        old = p.evaluate('F')
        self.assertIn('16 to 24', self.edit('F', 'ML_outline arched chair 100x40'))
        self.assertEqual(p.evaluate('F'), old)
        rows = p.evaluate('''async () => {
            const out=[];
            for(const t of ['bunk bed with a left ladder 38x34',
                    '34 tall by 38 across, stacked beds with steps on the right',
                    'greenhouse with a right door 28x26','glasshouse, left door, 28 wide and 26 high',
                    'narrow tall lighthouse with three stripes','wide short hourglass with four posts']){
                const r=await VDModel.fromText('outline '+t);
                out.push([r.width,r.height,r.variant,r.F]);
            }
            return out;
        }''')
        self.assertEqual([r[:3] for r in rows], [[38,34,0],[38,34,1],[28,26,1],
                                                [28,26,0],[18,52,1],[30,32,1]])
        self.assertEqual(len(set(r[-1] for r in rows)),6)
        self.edit('F','ML_outline bunk bed 38x34 with right ladder')
        before=p.evaluate('F')
        self.edit('G','ML_rotate the whole scene in 3D every 8 seconds')
        self.assertNotEqual(self.frame(0),self.frame(1800))
        self.assertEqual(p.evaluate('F'),before)

    def test_designed_mesh_styles_and_motion(self):
        p = self.page
        old_g = p.evaluate('G')
        self.assertIn('mesh · modern chair', self.edit('F', 'ML_mesh chair', type_keys=True))
        self.assertEqual(p.evaluate('G'), old_g)
        self.assertIn('H*0', p.evaluate('F'))
        frame = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in frame[0::4]+frame[1::4]), .851)
        rows = p.evaluate("""async () => {
            const results=[];
            for(const text of ['3D detailed laptop','mesh laptop','clean mesh laptop','3D laptop']){
                const r=await VDModel.fromText(text);
                results.push([r.key,r.style,r.F,r.fBytes===new TextEncoder().encode(r.F).length]);
            }
            return results;
        }""")
        self.assertEqual(rows[0], rows[1])
        self.assertEqual([r[1] for r in rows], ['all','all','creases',None])
        self.assertTrue(all(r[-1] for r in rows))
        self.assertEqual(len(set(r[2] for r in rows)), 3)
        self.assertIn('crease edges', self.edit('F', 'ML_clean mesh laptop'))
        self.assertEqual(p.evaluate('G'), old_g)
        before = p.evaluate('F')
        self.assertIn('Try mesh', self.edit('F','ML_mesh extraterrestrial'))
        self.assertEqual(p.evaluate('F'), before)
        self.edit('F', 'ML_clean mesh laptop')
        self.edit('G', 'ML_rotate the whole scene in 3D every 8 seconds')
        self.assertIn('Vw=', p.evaluate('G.join(",")'))
        self.assertNotEqual(self.frame(0), self.frame(1600))
        self.assertEqual(p.evaluate('F'), before)

    def test_hand_written_and_ambiguous(self):
        self.edit('F', WHEELS)
        start = self.page.evaluate('[F,G]')
        self.assertIn('Which part', self.edit('G','ML_spin a wheel'))
        self.assertEqual(self.page.evaluate('[F,G]'), start)
        self.assertIn('already has', self.edit('G','Alpha.v=.3,ML_rotate the red wheel'))
        self.assertEqual(self.page.evaluate('[F,G]'), start)
        self.assertIn('rotate Beta', self.edit('G',
            'ML_rotate the red wheel every 8 seconds,ML_spin the smaller wheel twice as fast'))
        self.frame(1000)
        self.assertEqual(self.page.evaluate('[D[L.Alpha][12],D[L.Beta][12]]'),[.625,.75])
        self.assertEqual(self.page.evaluate('F'),start[0])
        self.assertIn('follow Alpha', self.edit('G','ML_make Alpha follow my finger'))
        self.page.evaluate('Mx=.18;My=-.12')
        self.frame(0)
        self.assertTrue(self.page.evaluate('D[L.Alpha][4]>0 && D[L.Alpha][5]<0'))

    def test_morph_coupling_and_hidden_parents(self):
        self.assertIn('motion',self.edit('F','ML_a blue butterfly'))
        before = self.page.evaluate('F')
        self.assertIn('H*0',before)
        self.assertIn('flap UpperWing, LowerWing',self.edit('G','ML_make the wings flap'))
        self.assertEqual(self.page.evaluate('F'),before)
        self.assertNotEqual(self.frame(0),self.frame(2000))
        self.edit('F','ML_two wheels with a connecting rod')
        self.assertIn('link Rod',self.edit('G','ML_make the connecting rod follow both wheels'))
        self.assertNotEqual(self.frame(0),self.frame(1000))
        self.assertEqual(self.page.evaluate('D[L.Left][12]'),self.page.evaluate('D[L.Right][12]'))

    def test_between_and_blink(self):
        self.edit('F', 'Orb=Dot*-12*.1u*v±.5*7a,West*-.65x=Block*-4*.2u*v±.5*3a,East*.65x=BoxB*-4*.2u*v±.5*3a')
        self.assertIn('between Orb', self.edit('G','ML_move the ball between the two boxes'))
        self.assertNotEqual(self.frame(0),self.frame(2000))
        self.edit('F','LightA*-.3x=Glow*-18*.2u*v±.5*7a,LightB*.3x=Beam*-18*.2u*v±.5*7a')
        self.assertIn('blink LightA, LightB', self.edit('G','ML_make the lights blink alternately'))
        self.frame(0)
        self.assertEqual(self.page.evaluate('[D[L.LightA][7],D[L.LightB][7]]'),[1,0])
        self.frame(500)
        self.assertEqual(self.page.evaluate('[D[L.LightA][7],D[L.LightB][7]]'),[0,1])

    def test_loader_and_cancellation(self):
        p=self.page
        p.evaluate("""updateD(['F:ML_Pin=Peg*-8*.2u*v±.5*3a','G:ML_Pin.x=.1'])""")
        self.frame(0)
        before=p.evaluate('[F,G]')
        self.assertIn('ML_Pin',before[0])
        self.assertIn('ML_Pin.x',before[1][0])
        p.evaluate("""()=>{window.oldPredict=VDModel.fromText;
            VDModel.fromText=()=>new Promise(resolve=>window.finishML=resolve)}""")
        f=p.locator('#FDiv')
        f.fill('ML_helicopter')
        f.press('Enter')
        f.fill('ML_try something else')
        p.evaluate("async()=>finishML(await oldPredict('a windmill'))")
        f.press('Escape')
        self.assertEqual(p.evaluate('[F,G]'),before)
        self.assertFalse(p.evaluate("editorText(FDiv).startsWith('ML_try')"))
        self.assertTrue(p.evaluate('mlUndo.hidden'))

    def test_rotated_camera_and_touch(self):
        self.edit('G','Vx=-.7,Vy=.31,Vz=.4,Vu=2,Vv=.23,Vw=-.05,Vo=.12,VP=1.6')
        self.frame(0)
        self.assertIn('recipe',self.edit('F','ML_three rows of five green triangles'))
        frame = self.frame(0)
        self.assertLessEqual(max(abs(x) for x in frame[0::4]+frame[1::4]), .851)
        self.edit('F','Disc=Sun*-16*.04u*.5v±.5*7a')
        self.assertIn('follow Disc', self.edit('G','ML_follow my finger'))
        self.page.evaluate('Mx=.4;My=-.3')
        self.frame(0)
        x,y=self.page.evaluate('[X[L.Sun],Y[L.Sun]]')
        self.assertAlmostEqual(x,.4,places=2)
        self.assertAlmostEqual(y,-.3,places=2)

    def test_save_ordinary_document_and_reopen(self):
        p=self.page
        self.edit('F','ML_a helicopter with six blades')
        self.assertIn('rotate MainRotor',self.edit('G','ML_rotate the main rotor clockwise every three seconds'))
        before=self.frame(780)
        with p.expect_download() as downloading:
            p.locator('#saveDButton').click()
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/'D_Repeat.txt'
            downloading.value.save_as(file)
            data=file.read_text()
            self.assertNotIn('ML_',data)
            self.assertIn('MainRotor.w=',data)
            self.assertIn(';F:'+p.evaluate('F')+';',data.replace('\n',''))
            self.edit('F','ML_five pine trees')
            p.locator('#loadFileButton').set_input_files(file)
            p.wait_for_function('F.includes("MainRotor")',polling=50)
            self.assertEqual(self.frame(780),before)

    def test_child_and_non_motion(self):
        self.edit('F','Stand=LeftDot*-12*-.35x*.12u*v±.5*7a*0g*0b+RightDot*-12*.35x*.12u*v±.5*7a*0r*0g')
        self.assertIn('pulse LeftDot',self.edit('G','ML_pulse the red circle'))
        self.frame(1000)
        a,b=self.page.evaluate('[D[L.LeftDot][10],D[L.RightDot][10]]')
        self.assertGreater(a,b)
        self.assertEqual(b,.12)
        before=self.page.evaluate('[F,G]')
        self.assertIn('Try rotate',self.edit('G','ML_build a house'))
        self.assertEqual(self.page.evaluate('[F,G]'),before)

    def test_mobile_single_file_direct_editors(self):
        with TemporaryDirectory() as tmp:
            build(Path(tmp))
            context=self.renderer.browser.new_context(offline=True,has_touch=True,is_mobile=True,
                                                      viewport={'width':393,'height':810})
            self.addCleanup(context.close)
            p=self.page=context.new_page()
            p.set_default_timeout(20000)
            errors=[]
            p.on('pageerror',lambda e: errors.append(str(e)))
            p.on('request',lambda r: errors.append(r.url) if r.url.startswith('http') else None)
            # Opaque origin with no file-system or network access.
            p.set_content('<input type=file><a>Open</a>')
            p.locator('input').set_input_files(Path(tmp)/'V.Offline.html')
            p.evaluate("document.querySelector('a').href=URL.createObjectURL(document.querySelector('input').files[0])")
            with p.expect_navigation(wait_until='load'):
                p.locator('a').tap()
            p.evaluate("window.issues=[]; alertDbg=s=>{if(s) issues.push(s)}")
            self.assertEqual(p.locator('#vdInput,#vdPrompt,#vdImage,#mlHint').count(),0)
            self.assertTrue(p.locator('#mlUndo').is_hidden())
            self.assertTrue(p.locator('#mlStatus').is_hidden())
            for query,channel in [('ML_red_apple',0),('ML_green apple',1),('ml_blue_apple',2)]:
                g=p.evaluate('G')
                self.assertIn('wireframe · apple',self.edit('F',query,type_keys=True))
                self.frame(0)
                self.assertTrue(p.evaluate('ch=>Bdc.length>0&&Bdc.every((v,i)=>i%4===3||v===Number(i%4===ch))',channel))
                self.assertEqual(p.evaluate('G'),g)
            self.assertIn('wireframe · bicycle', self.edit('F', 'ML_3D bicycle with a rear rack and pedals'))
            self.frame(0)
            self.assertIn('workshop',self.edit('F','ML_For my pocket compass, put four divisions on the dial. Close it with a hinged lid and leave off the cord ring.'))
            self.frame(0)
            self.assertIn('F bytes',self.edit('F','ML_red_russet_apple'))
            self.frame(0)
            f=p.evaluate('F')
            self.assertIn('AppleKeys',f)
            self.edit('G','ML_rotate the whole scene in 3D every 8 seconds')
            self.assertEqual(f,p.evaluate('F'))
            self.assertNotEqual(self.frame(0),self.frame(520))
            self.assertFalse(errors)
