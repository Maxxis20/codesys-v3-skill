# project.py - once after cds.sh new pumpstn: the library DevLib and the cycle of the task (cds.sh job project.py)
library('DevLib')
t = one('MainTask')
t.interval, t.interval_unit = '100', 'ms'
prj().save()
print('libraries:', [str(r.name) for r in app().get_library_manager().references], 'cycle', t.interval, t.interval_unit)
