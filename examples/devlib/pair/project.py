# project.py - once after cds.sh new devpair: the library DevLib and a short cycle, most of it filled with the calls (cds.sh job pair/project.py)
library('DevLib')
library_info('DevLib')
t = one('MainTask')
t.interval, t.interval_unit = '10', 'ms'
prj().save()
