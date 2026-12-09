"""Pool integration checks. Fake values and detectors only, no model/network."""
import threading
import time
import pytest
from swapback import core
from swapback.newmean import NewmeanDetector, normalize_config
from test_newmean import FakeRedactor

@pytest.fixture
def factory(monkeypatch):
    made=[]
    def create(self):
        r=FakeRedactor([('Mira Testwell','PERSON'),('mira@example.invalid','EMAIL')]);made.append(r);return r
    monkeypatch.setattr('swapback.newmean._import_newmean',lambda:object())
    monkeypatch.setattr(NewmeanDetector,'_create_redactor',create)
    return made

def test_bounds_and_default(factory):
    assert NewmeanDetector().pool_size==1
    for value in [True,0,3,1.5,'2']:
        with pytest.raises(ValueError):NewmeanDetector(pool_size=value)
        with pytest.raises(ValueError):normalize_config({'pool_size':value})
    assert normalize_config({'pool_size':2})['pool_size']==2

def test_equivalence_summary_info_close(factory):
    a=NewmeanDetector();p=NewmeanDetector(pool_size=2)
    for text in ['Unicode Zoë 東京 Mira Testwell','«PERSON_1» mira@example.invalid','Escaped \\u004dira Testwell']:
        for _ in range(3):assert a.find(text)==p.find(text)
    assert p.summary()['loaded_instances']==2
    assert p.info()==a.info()
    p.close();assert p.summary()['loaded'] is False
    assert all(x.closed for x in factory[1:])
    assert p.find('Mira Testwell')==a.find('Mira Testwell')

def test_queued_timeout_and_configured_message(factory):
    p=NewmeanDetector(pool_size=2)
    with p._pool.borrow(),p._pool.borrow():
        core._TL.deadline=(time.monotonic()+0.01,0.01)
        try:
            with pytest.raises(core.ScrubError,match='0.01 s'):p.find('Mira Testwell')
        finally:core._TL.deadline=None
    assert len(p._pool.available)==2

def test_close_waits_for_active_user(factory):
    p=NewmeanDetector(pool_size=2);entered=threading.Event();release=threading.Event()
    def borrow():
        with p._pool.borrow():entered.set();release.wait(1)
    worker=threading.Thread(target=borrow);worker.start();assert entered.wait(1)
    closed=threading.Event()
    closer=threading.Thread(target=lambda:(p.close(),closed.set()));closer.start()
    assert not closed.wait(.02);release.set();worker.join(1);closer.join(1);assert closed.is_set()

def test_full_scrub_request_equivalence(factory):
    import copy
    bodies=[{'messages':[{'role':'user','content':x}]} for x in ['Zoë 東京 Mira Testwell','«PERSON_1» mira@example.invalid','Escaped \\u004dira Testwell']]
    bodies.append({'messages':[{'role':'system','content':'Customer workflow'},{'role':'user','content':'mira@example.invalid'},{'role':'assistant','content':'Mira Testwell'}]})
    def run(n,body):
        cfg=dict(core.DEFAULTS,newmean={'size':'small','pool_size':n})
        s=core.Scrubber(cfg=cfg,known=[],private=[],vault_path=':memory:')
        value=copy.deepcopy(body);counts={};s.scrub_request(value,counts)
        return value,counts,dict(s.rev)
    for body in bodies:
        a=run(1,body)
        assert all(run(2,body)==a for _ in range(3))
