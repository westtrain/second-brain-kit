import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import continuity as c
import session_sync

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=None, input=None):
    return subprocess.run([str(x) for x in args], cwd=cwd, input=input, text=True,
                          capture_output=True, check=True)


def payload():
    return dict(focus='Continue synthetic timeout change', done=['Characterized behavior'],
                remaining=['Implement'], constraints=['timeout < 2000ms', 'value > 261; never >= 261', '``` remains literal'],
                decisions=['Preserve boundary'], uncertainties=['Deployment unverified'], references=['projects/demo.md'])


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'brain'
        self.root.mkdir()
        (self.root / 'system').mkdir()
        (self.root / 'AGENTS.md').write_text('Synthetic rules')
        (self.root / 'system/scope.json').write_text('{"scope":"personal"}')
        (self.root / 'system/project-registry.json').write_text(json.dumps({'version':1,'projects':[
            {'id':'demo','title':'Demo','purpose':'Synthetic','source':'test','aliases':[],'session_groups':[]}]}))
        run('git','init','-b','main',self.root)
        run('git','config','user.name','Synthetic',cwd=self.root)
        run('git','config','user.email','synthetic@localhost',cwd=self.root)
        run('git','add','.',cwd=self.root)
        run('git','commit','-m','initial',cwd=self.root)

    def event(self, data=None, session='test'):
        return session_sync.record(self.root,'demo',session,'synthetic','2026-12-01',c.handoff_body(data or payload()))['id']

    def test_scope_mismatch_and_symlink_rejected(self):
        with self.assertRaises(ValueError): c.selected_root(self.root,'work')
        p = self.root / 'system/scope.json'
        p.unlink(); p.symlink_to(self.root / 'AGENTS.md')
        with self.assertRaises(ValueError): c.selected_root(self.root,'personal')

    def test_constraints_roundtrip_and_explicit_selection(self):
        first = self.event()
        second_data = payload(); second_data['constraints']=['A different claim']
        self.event(second_data, 'second')
        listing = c.resume(self.root,'demo')
        self.assertIsNone(listing['selected_handoff'])
        self.assertEqual(len(listing['pending']),2)
        self.assertEqual(c.resume(self.root,'demo',first)['selected_handoff']['content'],payload())

    def test_integrated_handoff_remains_discoverable(self):
        event=self.event()
        (self.root/'projects').mkdir()
        (self.root/'projects/demo.md').write_text('---\nstatus: draft\nupdated: 2026-12-01\nas_of: 2026-12-01\nsource: test\nintegrated_sessions: '+json.dumps([event])+'\n---\n# Demo\n')
        result=c.resume(self.root,'demo',event)
        self.assertEqual(result['pending'],[])
        self.assertEqual(result['selected_handoff']['content'],payload())

    def test_no_partial_constraints_when_budget_exceeded(self):
        data=payload(); data['constraints']=['x'*5000]
        event=self.event(data)
        with self.assertRaisesRegex(ValueError,'context exceeds'): c.resume(self.root,'demo',event,1000)
        self.assertEqual(c.resume(self.root,'demo',event)['selected_handoff']['content'],data)

    def test_tampered_event_and_wrong_id_rejected(self):
        event=self.event()
        with self.assertRaises(ValueError): c.resume(self.root,'demo','f'*64)
        p=self.root/'sessions/demo'/f'{event}.md';p.write_text(p.read_text()+'tampered')
        with self.assertRaises(ValueError): c.resume(self.root,'demo',event)

    def test_unknown_fields_and_secrets_rejected_before_save(self):
        data=payload();data['extra']='Unexpected'
        with self.assertRaises(ValueError): c.handoff_body(data)
        data=payload();data['constraints']=['ghp_'+'a'*30]
        with self.assertRaises(ValueError): c.handoff_body(data)
        data=payload();data['constraints']=['password: '+'synthetic-value']
        with self.assertRaises(ValueError): c.handoff_body(data)

    def test_stale_worktree_detected_without_mutating_it(self):
        old=self.base/'old'
        run('git','worktree','add','-b','task',old,cwd=self.root)
        (self.root/'new.txt').write_text('new')
        run('git','add','new.txt',cwd=self.root);run('git','commit','-m','new',cwd=self.root)
        before=c.git(old,'rev-parse','HEAD')
        result=c.checkout_state(self.root,old)
        self.assertTrue(result['read_canonical']);self.assertEqual(result['canonical_only_commits'],1)
        self.assertEqual(c.git(old,'rev-parse','HEAD'),before)
        unrelated=self.base/'other';unrelated.mkdir()
        self.assertFalse(c.checkout_state(self.root,unrelated)['same_repository'])

    def test_failed_automation_is_not_healthy(self):
        automation=self.root/'automation';automation.mkdir()
        (automation/'schedule_state.py').write_text('import json\nprint(json.dumps('+repr({'due':['integration'],'tasks':{'integration':{'outcome':'failed','reason':'private prompt'}}})+'))')
        root,safe=c.selected_root(self.root,'personal')
        result=c.automation_status(root,safe)
        self.assertEqual(result['status'],'attention')
        self.assertNotIn('private prompt',json.dumps(result))

    @unittest.skipUnless((ROOT / "scripts/init_brain.py").exists(), "initializer is a toolkit feature")
    def test_saves_via_existing_workflow_and_resumes_in_fresh_process(self):
        target=self.base/'generated'
        run(sys.executable,ROOT/'scripts/init_brain.py','--target',target)
        catalog=json.loads(run(sys.executable,target/'scripts/session_sync.py','catalog',cwd=target).stdout)
        req={'expected_registry':catalog['expected_registry'],'entry':{'id':'demo','title':'Demo','purpose':'Synthetic','source':'test','aliases':[],'session_groups':[]}}
        run(sys.executable,target/'scripts/sync_workflow.py','register','--risk','routine',cwd=target,input=json.dumps(req))
        args=[sys.executable,target/'scripts/continuity.py','--root',target,'--scope','personal']
        result=json.loads(run(*args,'handoff','--project','demo','--session','fresh','--source','synthetic','--observed','2026-12-01','--risk','routine',cwd=target,input=json.dumps(payload())).stdout)
        self.assertEqual(result['state'],'merged')
        event=result['result']['id']
        selected=json.loads(run(*args,'resume','--project','demo','--event',event,cwd=target).stdout)
        self.assertEqual(selected['selected_handoff']['content'],payload())
        again=json.loads(run(*args,'handoff','--project','demo','--session','fresh','--source','synthetic','--observed','2026-12-01','--risk','routine',cwd=target,input=json.dumps(payload())).stdout)
        self.assertEqual(again['state'],'existing')
        self.assertEqual(c.git(target,'status','--porcelain'),'')
        from unittest.mock import patch
        with patch.object(c.subprocess, 'run', side_effect=AssertionError('no writes permitted')):
            with self.assertRaises(ValueError): c.selected_root(target, 'work')


if __name__=='__main__': unittest.main()
