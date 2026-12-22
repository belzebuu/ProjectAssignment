#DATADIR=data/
#DATADIR=../ProjectAssignment_git_imada/data/
#DATADIR=/home/marco/workspace/git/TT/ProjectAssignment_git_imada/data

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c 
# With pipefail, the pipeline fails if either the solver or tee fails. -e makes
# the shell stop for ordinary command failures; make also stops and does not
# execute later recipe lines.

HOST=$(shell hostname)

ifeq (${HOST},SDU-131257) #ADM-131257-Mac)
	# DATADIR=/Users/march/workspace/git/flask/Assignment/Assign/data/
	SYSTEMDIR=/Users/march/workspace
else
	# DATADIR=/home/marco/workspace/git/flask/Assignment/Assign/data/
	SYSTEMDIR=/home/marco/workspace
endif

DATADIR=/Users/march/workspace/git/TT/ProjectAssignment_git_imada/data/2024-ff501/20240304_004053
DATADIR=/home/marco/workspace/git/EMT/ProjectAssignment_gitsdu/data
DATADIR=/Users/march/workspace/github/EMT/ProjectAssignment_gitsdu/data/2025-psy
DATADIR=/Users/march/workspace/github/EMT/ProjectAssignment_gitsdu/data/2026-bapsy
DATADIR=/Users/march/workspace/github/EMT/ProjectAssignment_gitsdu/data/2026-psy

#DATADIR=/home/marco/Teaching/Bachelor/aaskh20/student_alloc/media
#CASE=2021-zhiru
#CASE=2019-bachelor
#CASE=2021-psy
#CASE=2022-badm500
#CASE=2022-ff501-mat
#CASE=2022-ff501
#CASE=2022-psy
CASE=2023-badm500/Assignment
CASE=2022-ff501
CASE=28022023_133345
CASE=2023-ff501
CASE=2024-ff501
CASE=2025-ff501
CASE=K04-2026-prepared
CASE=BAPSY2026
CASE=K04-2027-prepared



PROGRAM=python3 adsigno/__main__.py
#PROGRAM=python3 -m adsigno 

RUN_FLAGS=-i --Wmethod owa --groups post --min_preferences 7 --cut_off_type stype --cut_off 2 # 2022-psy
RUN_FLAGS=--Wmethod owa --groups pre --min_preferences 6 # 2022-BADM500
RUN_FLAGS=-e --Wmethod owa --groups pre --min_preferences 5 # 2023-BADM500
RUN_FLAGS=-i --groups post --min_preferences 7 # 2022-
RUN_FLAGS=-e -i --Wmethod owa --groups post --min_preferences 7 --cut_off_type 1 --cut_off 2 -p # 2025-psy


OUTPUT_FLAGS=--allow_unassigned --min_preferences 5
OUTPUT_FLAGS=--allow_unassigned --prioritize_all --min_preferences 5
OUTPUT_FLAGS=-e --min_preferences 7
OUTPUT_FLAGS=-e -g post -w owa -m 7 # 2025-psy




OUTPUTDIR=${DATADIR}/${CASE}/res


projects: # careful, read README.md.old before use. It should not be necessary anymore
	python3 src/update_projects.py  ${DATADIR}/${CASE}


$(OUTPUTDIR): 
	mkdir -p ${OUTPUTDIR}

$(SOLDIR): | ${OUTPUTDIR}
	mkdir -p ${SOLDIR}



assignment: | $(SOLDIR)
	${PROGRAM} ${DATADIR}/${CASE} -g post

bapsy: | $(SOLDIR)
	${PROGRAM} -e -g pre -w identity -m 5 -p -o ${OUTPUTDIR} ${DATADIR}/${CASE}  | tee ${OUTPUTDIR}/log.txt

psy: | $(SOLDIR)
	${PROGRAM} ${DATADIR}/${CASE}  | tee ${DATADIR}/${CASE}/log.txt



badm: | $(SOLDIR)
	${PROGRAM} ${DATADIR}/${CASE} | tee ${DATADIR}/${CASE}/log.txt


ff501: $(SOLDIR)
	${PROGRAM} -g post -w owa -i -m 7 ${DATADIR}/${CASE} | tee ${DATADIR}/${CASE}/log.txt


ff5012026:
	$(eval DATADIR = ${SYSTEMDIR}/github/EMT/ProjectAssignment_gitsdu/data)
	$(eval CASE = 2026-ff501)
	$(eval EXCEL_FILE = FF501-2026-data.xlsx)
	$(eval SOLDIR = ${DATADIR}/${CASE}/sln)
	$(eval FLAGS = -g post -w owa -i -m 7)
	${PROGRAM} ${FLAGS} ${DATADIR}/${CASE}/${EXCEL_FILE} | tee ${DATADIR}/${CASE}/log.txt
	yes | python3 adsigno/solution_report.py ${FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${CASE}/${EXCEL_FILE}
	yes | python3 adsigno/solution_report_admin.py ${FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${CASE}/${EXCEL_FILE}


bapsy2026:
	$(eval DATADIR = ${SYSTEMDIR}/github/EMT/ProjectAssignment_gitsdu/data)
	$(eval CASE = 2026-bapsy)
	$(eval EXCEL_FILE = BAPSY2026.xlsx)
	$(eval SOLDIR = ${DATADIR}/${CASE}/res/sln)
	$(eval FLAGS = -x continue -e -g pre -w owa -m 5 -c 1 -t 1)
	${PROGRAM} ${FLAGS} ${DATADIR}/${CASE}/${EXCEL_FILE} | tee ${DATADIR}/${CASE}/log.txt
	yes | python3 adsigno/solution_report.py ${FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${CASE}/${EXCEL_FILE}
	yes | python3 adsigno/solution_report_admin.py ${FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${CASE}/${EXCEL_FILE}


spds800:
	$(eval DATADIR=${SYSTEMDIR}/github/EMT/ProjectAssignment_gitsdu/data/2027-spds800)
	$(eval XLSX_OR_CSVDIR = SPDS800-2027-data.xlsx)
	$(eval SOLDIR = ${DATADIR}/res/sln)
	$(eval OUTPUTDIR=${DATADIR}/res)
	$(eval LOGDIR=${DATADIR}/log)
	$(eval RUN_FLAGS=-e -g pre -w owa --min_preferences 7 --execution_mode continue -o ${OUTPUTDIR} -l ${LOGDIR}/run.log)
	$(eval OUTPUT_FLAGS=-e -g pre -w owa --min_preferences 7 -u --execution_mode continue -o ${OUTPUTDIR}/.. -l ${LOGDIR}/run_report.log)
	mkdir -p $(SOLDIR) 
	mkdir -p $(LOGDIR)	
	${PROGRAM} ${RUN_FLAGS} ${DATADIR}/${XLSX_OR_CSVDIR}  | tee ${LOGDIR}/spds800.stdout
	printf 'y' | python3 adsigno/solution_report_admin.py ${OUTPUT_FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${XLSX_OR_CSVDIR}
	printf 'y' | python3 adsigno/solution_report.py ${OUTPUT_FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}/${XLSX_OR_CSVDIR}
	
spds800csv:
	$(eval XLSX_OR_CSVDIR = prepared)
	$(eval DATADIR=${SYSTEMDIR}/github/EMT/ProjectAssignment_gitsdu/data/2027-spds800/${XLSX_OR_CSVDIR})
	$(eval SOLDIR = ${DATADIR}/res/sln)
	$(eval OUTPUTDIR=${DATADIR}/res)
	$(eval LOGDIR=${DATADIR}/log)
	$(eval RUN_FLAGS=-e -g pre -w owa --min_preferences 7 --execution_mode continue -o ${OUTPUTDIR} -l ${LOGDIR}/run.log)
	$(eval OUTPUT_FLAGS=-e -g pre -w owa --min_preferences 7 -u --execution_mode continue -o ${OUTPUTDIR}/.. -l ${LOGDIR}/run_report.log)
	mkdir -p $(SOLDIR) 
	mkdir -p $(LOGDIR)
	${PROGRAM} ${RUN_FLAGS} ${DATADIR}  | tee ${LOGDIR}/spds800.stdout
	printf 'y' | python3 adsigno/solution_report_admin.py ${OUTPUT_FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}
	printf 'y' | python3 adsigno/solution_report.py ${OUTPUT_FLAGS} -s ${SOLDIR}/sol_001.txt ${DATADIR}
	



run:
	${PROGRAM} ${RUN_FLAGS} -o ${OUTPUTDIR} ${DATADIR}/${CASE}  | tee ${DATADIR}/${CASE}/log.txt


yrun:
	yes | ${PROGRAM} ${RUN_FLAGS} -o ${OUTPUTDIR} ${DATADIR}/${CASE}  | tee ${DATADIR}/${CASE}/log.txt
	

output: | $(OUTPUTDIR)
	yes | python3 adsigno/solution_report.py ${OUTPUT_FLAGS} -s ${OUTPUTDIR}/sln/sol_001.txt -o ${OUTPUTDIR} ${DATADIR}/${CASE} 
	yes | python3 adsigno/solution_report_admin.py ${OUTPUT_FLAGS} -s ${OUTPUTDIR}/sln/sol_001.txt -o ${OUTPUTDIR} ${DATADIR}/${CASE} 
	# Rscript scripts/make_gtables.R


publish: 
	#/bin/rm -rf /home/marco/public_html/out/
	#/bin/mkdir -p /home/marco/public_html/out/
	#/bin/cp -rf out /home/marco/public_html/
	#cp -f out/* /home/marco/public_html/ff501-2022/
	#cp -f out/* ~/public_html/BADM500/2023/a/
	cp -f out/* ~/public_html/Teaching/FF501/Ekstern/2023/out
 
install: #editable install
	pip3.8 install -e .


list:
	pip3.8 list


requirements:
	pipreqs .


docker:
	docker run -it --rm -v ${PWD}:/mnt --entrypoint=bash ubuntu:focal
	apt update && apt install python3 python3-pip python3-distro-info python-debian libfuzzy-dev -y
	pip install -U setuptools pip
	python3 -m pip install ssdeep
