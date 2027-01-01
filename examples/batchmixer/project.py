# project.py - once after cds.sh new batchmixer: the libraries and the cycle of the task; one pass of the plant and the program is 0.1 s of
# their time, the task calls as many passes as are due (cds.sh job project.py)
library('DevLib')
library_info('DevLib')                                  # LibInfo.sDevLib in the PLC: which library is loaded
library('SysTimeRtc')
library('SysFile')
t = one('MainTask')
t.interval, t.interval_unit = '20', 'ms'
prj().save()
print('libraries:', [str(r.name) for r in app().get_library_manager().references], 'cycle', t.interval, t.interval_unit)
if not one('Main'):
    app().create_visualobject('Main')    # brings the visualisation libraries, which FB_BTREND needs; page.py fills it
for o in prj().find('TargetVisu', True):
    o.remove()
