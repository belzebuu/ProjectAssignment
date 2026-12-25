#! /usr/bin/python
# coding=utf-8

import sys
import os
import csv
import json
import codecs
from pathlib import Path
import pandas as pd
from collections import defaultdict
from collections import OrderedDict
import adsigno.utils as utils

import itertools
import random
import string
import numpy
import pprint
import adsigno.ravel_topics_1 as ravel_topics_1
import adsigno.ravel_topics_2 as ravel_topics_2
import logging
import yaml

logger = logging.getLogger(__name__)

random.seed(3)


class Problem:
    options: dict

    def __init__(self, options=None, keep_original_priorities=False):
        if options is None or options.input_path is None:
            raise SystemError("Missing info to 'process'.")

        #################################################
        # needed here for adsigno

        if options.input_path.is_file() and options.input_path.suffix in [".xlsx", ".xls"]:
            options.excel_file = True 
        elif options.input_path.is_dir():
            options.excel_file = False 
            #data_dirname = input_path
        else:
            raise SystemError(
                f"The path '{options.input_path}' does not exist or it is not an Excel file."
            )
        
        if options.output_dir is None:
            if options.excel_file:
                options.output_dir = options.input_path.parent
            else:
                options.output_dir = options.input_path
        else:
            options.output_dir=Path(options.output_dir)

        if "log_config" not in options:            
            options.log_config = Path(__file__).parent / "logging.yaml"

        with open(options.log_config, 'r') as stream:
            lconfig = yaml.load(stream, Loader=yaml.FullLoader)
        if options.logging_file is not None:
            # Redirect the 'file' handler of logging.yaml to the requested path.
            # (basicConfig would be a no-op here: dictConfig already set root handlers.)
            options.logging_file.parent.mkdir(parents=True, exist_ok=True)
            lconfig['handlers']['file']['filename'] = str(options.logging_file)
        logging.config.dictConfig(lconfig)

        logging.info(yaml.dump(options))
        ####################################################

        self.cml_options = options

        input_path = Path(self.cml_options.input_path)  # Ensure it's a Path object
        self.study_programs = set()

        # excel_file = self._find_excel_file(data_dirname)
        if self.cml_options.excel_file:
            logging.info(f"Reading from Excel file: {self.cml_options.input_path}")
            xl = pd.ExcelFile(self.cml_options.input_path)
            teachers_df = xl.parse("Teachers")
            topics_df = xl.parse("Topics")
            students_df = xl.parse("Students", dtype={"priority_list": str})

            self.restrictions = self.read_restrictions_from_teachers_and_topics(
                teachers_df, topics_df
            )

            self.team_details = self._expand_topics_from_excel(topics_df, teachers_df)
            self.teams_per_topic, self.advisors = self.arrange_teams_per_topic(
                self.team_details
            )
            self.student_details, self.priorities, self.groups, self.std_type = self.read_students_from_excel(students_df)
            self.valid_prjtype = self.type_compliance(self.cml_options.input_path.parent)
        else:            
            self.restrictions = self.read_restrictions(self.cml_options.input_path)
            # it assumes restrictions have been created with a script from Teachers
            # so it does not compare restrictions with those from teachers.
            
            self.team_details, self.teams_per_topic, self.advisors = self.read_projects(
                self.cml_options.input_path
            )
            
            self.student_details, self.priorities, self.groups, self.std_type = (
                self.read_students(self.cml_options.input_path)
            )
            
            self.valid_prjtype = self.type_compliance(self.cml_options.input_path)
        
        # DF = pd.DataFrame.from_dict(self.team_details,orient="index")
        # print(DF)
        

        self.check_topics_have_teachers(self.team_details, self.advisors)
        self.restrictions = self.update_and_tighten_restrictions(self.restrictions,self.advisors,self.teams_per_topic)


        if not keep_original_priorities:
            self.tighten_student_priorities()

        # self.check_tot_capacity()
        try:
            self.check_capacity(self.cml_options.groups == "pre")
        except utils.MissingCapacity as e:
            if self.cml_options.allow_unassigned:
                self.add_capacity(self.cml_options.groups == "pre")
                logging.warning(
                    "Missing capacity and but unassigned students allowed: capacity added and grouping set to 'pre' prior to assignment"
                )
            else:
                logging.warning(e)
                # raise SystemExit
        
        self.std_values, self.std_ranks_av, self.std_ranks_min = (
            self.calculate_ranks_and_values()
        )
        
        self.write_logs(self.cml_options.output_dir)        
        
        # self.minimax_sol = self.minimax_sol(data_dirname)
        self.minimax_sol = 0

        logging.info("Read instance... Done")
        # self.__dict__.update(kwds)

    def program_transform(self, program):
        # study_programs = ["anvendt matematik", "biokemi og molekylær biologi", "biologi", "biomedicin", "datalogi", "farmaci","fysik","kemi", "matematik", "psychology"]
        program = program.lower()
        self.study_programs.add(program)
        # if program not in study_programs:
        #    sys.exit("program not recognized: {}".format(program))
        return program

    def read_projects(self, data_dirname):
        """It must come after restrictions"""
        if self.cml_options.expand_topics:
            topic_details = self.read_topics(data_dirname)
            team_details = ravel_topics_1.expand_topics(
                topic_details, self.restrictions
            )
            teams_per_topic, advisors = self.arrange_teams_per_topic(team_details)
        else:
            team_details = self.read_teams(data_dirname)
            teams_per_topic, advisors = self.arrange_teams_per_topic(team_details)
        return team_details, teams_per_topic, advisors

    def read_projects_file(self, data_dirname):
        projects_file = data_dirname / "projects.csv"
        if not projects_file.exists():
            projects_file = data_dirname / "Topics.csv"
            if not projects_file.exists():
                sys.exit(f"File {data_dirname}/projects.csv or Topics.csv missing\n")

        logging.info("read " + str(projects_file))

        with open(projects_file, "r", encoding="utf-8") as f:
            first_line = f.readline()

        separator = ";" if first_line.count(";") > first_line.count(",") else ","
        # We assume header to be:
        # ID;team;title;size_min;size_max;type;prj_id;instit;institute;mini;wl;teachers;email
        # from adsigno:
        # ID;team;title;min_cap;max_cap;type;prj_id;instit;institute;mini;wl;teachers;email
        # NEW: ProjektNr; Underprojek; Projekttitel; Min; Max;Projekttype; ProjektNr  i BB; Institut forkortelse; Institutnavn; Obligatorisk minikursus; Gruppeplacering
        # OLD: ProjektNr; Underprojek; Projekttitel; Min; Max;Projekttype; ProjektNr  i BB; Institut forkortelse; Obligatorisk minikursus; Gruppeplacering
        # NEW: from template: 
        # project_number,project_name,description,number_of_teams,min,max,institute,institute_short,type,advisor_main,email,co_advisors,location,requirements


        project_table = pd.read_csv(projects_file, sep=separator)
        logging.debug(project_table)

        if "team" in project_table:
            project_table.team = project_table.team.fillna("")
        elif "number_of_teams" in project_table:
            project_table.number_of_teams = project_table.number_of_teams.fillna("")
        else:
            raise ("team or number_of_teams missing in topics")

        if "instit" in project_table.columns:
            project_table["institute_short"] = project_table.instit.fillna("")
        elif "institute_short" in project_table.columns:
            project_table.institute_short = project_table.institute_short.fillna("")
        else:
            raise ValueError("instit or institute_short missing in topics")

        if "main_advisor" in project_table.columns:
            project_table.main_advisor = project_table.main_advisor.astype(str)
        elif "advisor_main" in project_table.columns:
            project_table["main_advisor"] = project_table.advisor_main.astype(str)
        elif "teachers" in project_table.columns:
            project_table["main_advisor"] = project_table.teachers.apply(
                lambda x: str(x).split(",")[0].strip() if pd.notna(x) else ""
            )
        else:
            raise ValueError(
                "main_advisor, advisor_main, or teachers missing in topics"
            )

        if "email" in project_table.columns:
            project_table.email = project_table.email.apply(lambda x: str(x).lower())
        else:
            project_table.email = project_table.ID.apply(lambda x: str(x).lower())

        if "min_cap" in project_table.columns:
            project_table.rename(columns={"min_cap": "size_min"}, inplace=True)
        if "max_cap" in project_table.columns:
            project_table.rename(columns={"max_cap": "size_max"}, inplace=True)
        if "min" in project_table.columns:
            project_table.rename(columns={"min": "size_min"}, inplace=True)
        if "max" in project_table.columns:
            project_table.rename(columns={"max": "size_max"}, inplace=True)

        if "ID" in project_table.columns:
            project_table.rename(columns={"ID": "topic_id"}, inplace=True)
        if "id" in project_table.columns:
            project_table.rename(columns={"id": "topic_id"}, inplace=True)

      
        if "proj_id" in project_table.columns:
            project_table.rename(columns={"proj_id": "topic_id"}, inplace=True)
        if "project_number" in project_table.columns:
            project_table.rename(columns={"project_number": "topic_id"}, inplace=True)

        # Remove rows where topic_id is NaN or empty string
        project_table = project_table[project_table['topic_id'].notna()]
        project_table = project_table[project_table['topic_id'].astype(str).str.strip() != ""]

        project_table.topic_id = project_table.topic_id.astype(str)

        if "project_name" in project_table.columns:
            project_table.rename(columns={"project_name": "title"}, inplace=True)
        else:
            project_table["project_name"] = project_table.topic_id.astype(str)


        return project_table

    def read_teams(self, data_dirname):
        """already expanded topics"""
        project_table = self.read_projects_file(data_dirname)

        project_table.index = project_table["topic_id"].astype(str) + project_table[
            "team"
        ].astype(str)  # project_table["prj_id"]
        team_details = project_table.to_dict("index", into=OrderedDict)
        # topics = {x: list(map(lambda p: p["team"], team_details[x])) for x in team_details}

        # OrderedDict(
        # ProjektNr=row[],
        # Undergruppe=line[1],
        # ProjektTitle=line[2].strip("\r\n\""),
        # Min=int(line[3]),
        # Max=int(line[4]),
        # ProjektType=line[5].lower(),
        # MinProjektType=self.program_transform(row["type"]),
        # ProjektNrBB=(len(line)>6 and line[6] or ""),
        # InstitutForkortelse=(len(line) > 6 and line[6] or ""),
        # Institut=(len(line)>6 and line[8] or ""),
        # Minikursus_obl=(len(line) > 6 and line[7] or ""),
        # Minikursus_anb=(len(line)==12 and line[10] or ""),
        # Gruppeplacering=(len(line) > 6 and line[8] or "")
        # Gruppeplacering=(((len(line)>6 and len(line)==12) and line[11]) or (len(line)>6 and line[10]) or "") # to take into account format before 2012
        # )
        
        for _, team in team_details.items():
            team["advisor_username"]= team["email"].split('@')[0]
            team["team_id"]=_

        logging.debug(project_table.type.unique())
        return team_details

    def read_topics(self, data_dirname):
        """Topics to expand in teams"""
        project_table = self.read_projects_file(data_dirname)

        project_table.index = project_table.topic_id.astype(
            str
        )  # project_table["ID"].astype(str) #+project_table["team"].astype(str)  # project_table["prj_id"]

        topic_details = project_table.to_dict("index", into=OrderedDict)
        # topics = {x: list(map(lambda p: p["team"], team_details[x])) for x in team_details}
        logging.debug(project_table.type.unique())

        return topic_details

    def arrange_teams_per_topic(self, team_details):
        topic_to_teams = defaultdict(list)
        for k, v in team_details.items():
            label = v["team_id"]
            topic_to_teams[v["topic_id"]] += [label]
            #    k: list(v) for k, v in project_table.groupby('ID')['team']}

        # full_details_dict = {k: v.to_dict("records") for k, v in project_table.groupby("ID")}
        # print(exam_dict)
        # print(topic_to_teams)

        teams_per_topic = defaultdict(list)
        #print(topic_to_teams)
        #print(team_details)
        for topic in topic_to_teams.keys():
            for t in topic_to_teams[topic]:
                _id = t #str(topic) + t.strip()
                teams_per_topic[topic].append(
                    utils.Team(
                        t,
                        team_details[_id]["size_min"],
                        team_details[_id]["size_max"],
                        team_details[_id]["type"],
                    )
                )

        advisors = dict()
        for _, x in team_details.items():  # doubles should just be overwritten
            #advisor_id = x["email"].split("@")[0].strip().lower()
            advisor_id = x["advisor_username"]
            d = {"teams_id": [_]}
            if "teachers" in x:
                d.update({"full_name": x["teachers"].split(",")[0]})
            elif "advisor_main" in x:
                d.update({"full_name": x["advisor_main"]})
            if advisor_id not in advisors:
                advisors[advisor_id] = d
            else:
                advisors[advisor_id]["teams_id"] += [_]

        # print(team_details.keys())
        # print(teams_per_topic.keys())
        # raise SystemExit
        return dict(teams_per_topic), dict(sorted(advisors.items()))

    # ------------------------------------------------------------------
    # Excel reading support
    # ------------------------------------------------------------------

    def _find_excel_file(self, data_dirname):
        """Return the single .xlsx file in data_dirname, or None."""
        excel_files = list(data_dirname.glob("*.xlsx"))
        if len(excel_files) == 1:
            return excel_files[0]
        if len(excel_files) > 1:
            logging.warning(
                f"Multiple Excel files found in {data_dirname}; falling back to CSV"
            )
        return None

    def _expand_topics_from_excel(self, topics_df, teachers_df):
        """Expand a Topics DataFrame into a team_details OrderedDict.

        Each topic row with number_of_teams=N is expanded into N team rows
        (letters a, b, c, …).  The advisor's SDU username is looked up from
        the Teachers sheet so that the constructed e-mail address can be used
        by arrange_teams_per_topic to key the advisors dict.
        """
        letters = string.ascii_lowercase[:26]

        # Build full_name → username mapping from Teachers sheet
        name_to_username = {}
        for _, row in teachers_df.iterrows():
            fname = row.get("full_name")
            uname = row.get("username")
            if pd.notna(fname) and pd.notna(uname):
                name_to_username[str(fname)] = str(uname).lower()

        team_details = OrderedDict()
        for _, topic in topics_df.iterrows():
            topic_id = str(int(topic["project_number"]))
            advisor_name = str(topic.get("advisor_main", ""))
            #email = f"{username}@sdu.dk" if username else "unknown@sdu.dk"
            email = str(topic.get("email", ""))
            username = name_to_username.get(advisor_name, topic.get("email","").split("@")[0].strip().lower())
            
            n_teams = int(topic.get("number_of_teams", 0))
            for i in range(n_teams):
                team_letter = letters[i]
                team_key = str(topic_id) + team_letter
                team_details[team_key] = {
                    "topic_id": topic_id,
                    "team_id": team_key,
                    "team": team_letter,
                    "title": str(topic.get("project_name", topic_id)),
                    "size_min": int(topic["min"]),
                    "size_max": int(topic["max"]),
                    "type": str(topic["type"]),
                    "prj_id": team_key,
                    "institute_short": str(topic.get("institute_short", "")),
                    "institute": str(topic.get("institute", "")),
                    "main_advisor": advisor_name,
                    "advisor_username": username,
                    "teachers": advisor_name,
                    "email": email,
                }

        logging.debug(
            f"Expanded {len(topics_df)} topics into {len(team_details)} teams from Excel"
        )
        return team_details

    def read_restrictions_from_teachers_and_topics(self, teachers_df, topics_df):
        """Build a restrictions list from the Teachers and Topics DataFrames.

        if teams_min/max or students_min/max not declared then:
            teams_max and students_max are derived from the Topics sheet
            (sum of number_of_teams and sum of number_of_teams*max per advisor).
        Admin rows in the Teachers sheet are excluded.
        """
        # Map advisor full_name → list of topic dicts
        advisor_topics: defaultdict[str, list[dict[str, int | str]]] = defaultdict(list)
        for _, topic in topics_df.iterrows():
            advisor_name = str(topic.get("advisor_main", "")).strip()
            topic_id = str(int(topic["project_number"])).strip()
            n_teams = int(topic.get("number_of_teams", 1))
            max_cap = int(topic["max"])
            advisor_topics[advisor_name].append(
                {"topic_id": topic_id, "n_teams": n_teams, "max": max_cap}
            )
      
        #print(advisor_topics)
        #print(topics_df.columns)
        restrictions: list[dict[str, object]] = []
        for _, teacher in teachers_df.iterrows():
            #if teacher.get("admin", False):
            #    continue
            full_name = str(teacher["full_name"]).strip()
            username = str(teacher["username"]).strip().lower()
            #print(advisor_topics)
            topics_data = advisor_topics.get(full_name, [])
            if not topics_data:
                logging.debug(
                    f"No topics found for teacher '{full_name}' ({username}); skipping"
                )
                utils.data_issue_continue(f"Teacher *{full_name}* without a topic (safe to leave them and continue) ", self.cml_options.execution_mode)
                
            restrictions.append(
                {
                    "full_name": full_name,
                    "username": username,
                    "teams_max": int(
                        teacher.get("teams_max", sum(t["n_teams"] for t in topics_data))
                    ),
                    "teams_min": int(teacher.get("teams_min", 0)),
                    "students_max": int(
                        teacher.get(
                            "students_max",
                            sum(t["n_teams"] * t["max"] for t in topics_data),
                        )
                    ),
                    "students_min": int(teacher.get("students_min", 0)),
                    "topics": [t["topic_id"] for t in topics_data],
                }
            )
        
        logging.info(
            f"Built {len(restrictions)} advisor restrictions from Excel Teachers sheet"
        )
        return restrictions


    def check_topics_have_teachers(self, team_details, advisors):
        for team, details in team_details.items():
            if details.get("advisor_username","") not in advisors:
                utils.data_issue_continue(f"Topic {details['topic_id']} has an advisor not listed among the teachers.", self.cml_options.execution_mode)


    def read_students(self, data_dirname):
        students_file = data_dirname / "students.csv"
        if not students_file.exists():
            students_file = data_dirname / "Students.csv"
            if not students_file.exists():
                sys.exit(f"File {data_dirname}/students.csv or Students.csv missing\n")

        logging.debug("read " + str(students_file))

        # grp_id;(group);username;type;priority_list;(student_id);full_name;email;timestamp
        # group is not needed
        # Detect separator by peeking at the first line
        with open(students_file, "r", encoding="utf-8") as f:
            first_line = f.readline()

        separator = ";" if first_line.count(";") > first_line.count(",") else ","
        student_table = pd.read_csv(
            students_file, sep=separator, converters={"priority_list": str}
        )
        return self._process_students_df(student_table)

    def read_students_from_excel(self, students_df):
        """Read students from an Excel Students sheet DataFrame."""
        student_table = students_df.copy()
        if "priority_list" in student_table.columns:
            student_table["priority_list"] = (
                student_table["priority_list"].fillna("").astype(str)
            )
        # Excel parses timestamps as pandas Timestamp; convert to ISO string for JSON serialisation
        if "timestamp" in student_table.columns:
            student_table["timestamp"] = student_table["timestamp"].apply(
                lambda x: (
                    x.isoformat() if pd.notna(x) and hasattr(x, "isoformat") else str(x)
                )
            )
        return self._process_students_df(student_table)

    def _process_students_df(self, student_table):
        """Process a students DataFrame into Problem data structures."""
        student_table["username"] = student_table["username"].fillna(
            pd.Series(
                "index" + student_table.index.astype(str), index=student_table.index
            )
        )

        student_table["username"] = student_table["username"].apply(str.lower)
        student_table.index = student_table["username"]
        logging.debug(student_table.dtypes)
        if pd.api.types.is_numeric_dtype(student_table["grp_id"]):
            try:
                student_table["grp_id"] = (
                    student_table["grp_id"].fillna(0).astype(int).astype(str)
                )
            except ValueError:
                logging.warning(
                    "grp_id column contains non-numeric values; treating as strings"
                )
                raise SystemError(
                    "grp_id column contains non-numeric values; cannot convert to int"
                )
        else:
            raise SystemError(
                "grp_id column contains non-numeric values; cannot convert to int"
            )

        if "last_sub" in student_table.columns:
            student_table.rename(columns={"last_sub": "timestamp"}, inplace=True)

        mask_removed = (
            student_table["priority_list"].isna()
            | (student_table["priority_list"].str.strip() == "")
)
        #removed_students = student_table[student_table["priority_list"].isna() | (student_table["priority_list"].str.strip() == "")]
        removed_students = student_table[mask_removed]
        if not removed_students.empty:
            logging.warning(f"{len(removed_students)} students with missing or empty priority list:\n{removed_students[["full_name","email"]]}")
        if self.cml_options.keep_unpronounced:
            topic_ids = self.teams_per_topic.keys()
            student_table.loc[mask_removed,"priority_list"] = f"({",".join(topic_ids)})"
            logging.warning(f"Imputing preferences to {len(mask_removed)} students with missing or empty priority list:\n{student_table.loc[mask_removed,["full_name","email","priority_list"]]}")        
        else:
            student_table = student_table[student_table["priority_list"].notna() & (student_table["priority_list"].str.strip() != "")]
            logging.warning(f"Removing {len(removed_students)} students with missing or empty priority list:\n{removed_students[["full_name","email"]]}")
        
        logging.debug(student_table)
        student_details = student_table.to_dict("index", into=OrderedDict)

        # for s in student_details:
        #    student_details[s]["priority_list"] = [
        #        int(x.strip()) for x in student_details[s]["priority_list"].split(",")]
        def handle_tie(part):
            ties = [x.strip() for x in part.split(",")]
            # random.shuffle(ties)
            return [ties]

        def process_string(instring):
            instring = instring.strip(",")
            # print(instring)
            if not instring:
                return []
            pos_s = instring.find("(")
            if pos_s == -1:
                return [[x.strip()] for x in instring.split(",")]
            else:
                pos_e = instring.find(")")
                return (
                    process_string(instring[0:pos_s])
                    + handle_tie(instring[pos_s + 1 : pos_e])
                    + process_string(instring[pos_e + 1 :])
                )

        # Note: we assume a well formed string
        for s in student_details:
            student_details[s]["priority_list_wties"] = student_details[s][
                "priority_list"
            ]
            student_details[s]["priority_list"] = process_string(
                str(student_details[s]["priority_list"]).strip()
            )
            prj_prioritized = len(
                utils.flatten_list_of_lists(student_details[s]["priority_list"])
            )
            if prj_prioritized < self.cml_options.min_preferences:
                logging.warning(
                    f" {prj_prioritized} < {self.cml_options.min_preferences} preferences for "
                    + student_details[s]["username"]
                )
                # raise SystemExit(
                #    "Found a student who declared less priorities than requested. The case needs handling.")

            if (
                self.cml_options.cut_off_type is not None
                and str(student_details[s]["stype"]) == self.cml_options.cut_off_type
            ):
                # We need to ensure all students have the exact same number of priorities
                # we cut off and if a group of ties exceeds the cut off size, we select
                # remaining at random
                tmp = []
                size = 0
                for _ in student_details[s]["priority_list"]:
                    tmp += [_]
                    size += len(_)
                    if size >= self.cml_options.cut_off:
                        break
                    # if len(_) + size <= self.cml_options.cut_off:
                    #    tmp += [_]
                    #    size += len(_)
                    # elif len(_) + size > self.cml_options.cut_off:
                    #    tmp += [random.choices(_,
                    #                           k=self.cml_options.cut_off - size)]
                    #    break
                    # else:
                    #    break
                # student_details[s]["priority_list"][:self.cml_options.cut_off]
                student_details[s]["priority_list"] = tmp
                logging.warning("Updated %s", student_details[s])

        # print(json.dumps(student_details,indent=4))

        priorities = {u: student_details[u]["priority_list"] for u in student_details}

        tmp = {
            u: (student_details[u]["grp_id"], student_details[u]["type"])
            for u in student_details
        }
        group_ids = {student_details[u]["grp_id"] for u in student_details}
        groups = {
            g: list(
                filter(
                    lambda u: student_details[u]["grp_id"] == g, student_details.keys()
                )
            )
            for g in group_ids
        }

        student_types = {student_details[u]["type"] for u in student_details}
        # print(student_types)
        std_type = {u: student_details[u]["type"] for u in student_details}

        return (student_details, priorities, groups, std_type)

    def write_logs(self, output_dirname):
        log = output_dirname / "log"
        os.makedirs(log, exist_ok=True)
        with codecs.open(
            os.path.join(log, "projects.json"), "w", "utf-8"
        ) as filehandle:
            json.dump(
                self.team_details,
                fp=filehandle,
                sort_keys=True,
                indent=4,
                separators=(",", ": "),
                ensure_ascii=False,
            )
        with codecs.open(
            os.path.join(log, "restrictions.json"), "w", "utf-8"
        ) as filehandle:
            json.dump(
                self.restrictions,
                fp=filehandle,
                sort_keys=True,
                indent=4,
                separators=(",", ": "),
                ensure_ascii=False,
            )
        with codecs.open(
            os.path.join(log, "advisors.json"), "w", "utf-8"
        ) as filehandle:
            json.dump(
                self.advisors,
                fp=filehandle,
                sort_keys=True,
                indent=4,
                separators=(",", ": "),
                ensure_ascii=False,
            )
        with codecs.open(
            os.path.join(log, "students.json"), "w", "utf-8"
        ) as filehandle:
            json.dump(
                self.student_details,
                fp=filehandle,
                sort_keys=True,
                indent=4,
                separators=(",", ": "),
                ensure_ascii=False,
            )
        with codecs.open(os.path.join(log, "ranks.json"), "w", "utf-8") as filehandle:
            sorted_computed_ranks = {
                x: sorted(self.std_ranks_av[x].items(), key=lambda item: item[1])
                for x in self.std_ranks_av
            }
            json.dump(
                sorted_computed_ranks,
                fp=filehandle,
                sort_keys=True,
                indent=4,
                separators=(",", ": "),
                ensure_ascii=False,
            )

    def calculate_ranks_and_values(self):
        std_values = {}
        std_ranks_av = {}
        std_ranks_min = {}
        for u in self.student_details:
            priorities = self.student_details[u]["priority_list"]

            # self.cml_options.min_preferences
            i = len(utils.flatten_list_of_lists(priorities))
            j = 1

            values = {}
            ranks_av = {}
            ranks_min = {}
            # print(priorities)
            for p in priorities:
                r = len(p)
                av_exp = sum(range(i - r + 1, i + 1)) / r
                av_rank = sum(range(j, j + r)) / r
                for t in p:
                    values[t] = 2**av_exp
                    ranks_av[t] = av_rank
                    ranks_min[t] = j
                j = j + r
                i = max(0, i - r)

            # we handle here also cases of students who did not input a preference list
            # we assign to them a value that is the average value among all available values
            # it should later imply that they get a large enough value as weight

            if self.cml_options.prioritize_all or len(priorities) == 0:
                prj_set = set(self.teams_per_topic.keys()).difference(
                    set(utils.flatten_list_of_lists(priorities))
                )
                prj_set = list(prj_set)
                if False:  # old way decide a random order but it may lead to suboptimal sol
                    prj_list = random.sample(prj_set, k=len(prj_set))
                    for p in prj_list:
                        values[p] = 2**i
                        ranks_av[p] = j
                        ranks_min[p] = j
                        j += 1
                else:
                    # print(prj_set)
                    # sum(prj_list)/len(prj_list)  # a large enough value
                    M = self.cml_options.min_preferences + 1
                    for p in prj_set:
                        values[p] = 2**0
                        ranks_av[p] = M
                        ranks_min[p] = M

            std_values[u] = values
            std_ranks_av[u] = ranks_av
            std_ranks_min[u] = ranks_min

        # print(std_ranks_av,std_values)
        # pprint.pprint()
        # raise SystemError
        return std_values, std_ranks_av, std_ranks_min

    def recalculate_ranks_values(self) -> None:
        self.std_values, self.std_ranks_av, self.std_ranks_min = (
            self.calculate_ranks_and_values()
        )

    def read_restrictions(self, data_dirname):
        """reads restrictions"""
        restrictions = dict()
        if os.path.exists(data_dirname / "restrictions.json"):
            restrictions = self.read_restrictions_json(data_dirname)
        elif os.path.exists(data_dirname / "restrictions.csv"):
            restrictions = self.read_restrictions_csv(data_dirname)
        elif os.path.exists(data_dirname / "Teachers.csv"):
            restrictions = self.read_restrictions_csv(data_dirname)
        else:
            sys.exit(
                f"File {data_dirname}/[restrictions|Teachers].[json|csv] missing\n"
            )
        for x in restrictions:
            x["username"]=x["username"].strip().lower()
            if "teams_min" not in x:
                x["teams_min"] = 0
            if "teams_max" not in x:
                x["teams_max"] = float("inf")
            if "students_min" not in x:
                x["students_min"] = 0
            if "students_max" not in x:
                x["students_max"] = float("inf")
        return restrictions

    def read_restrictions_json(self, data_dirname):
        """reads restrictions"""
        with open(data_dirname / "restrictions.json", "r") as jsonfile:
            restrictions = json.load(jsonfile)
        for r in restrictions["nteams"]:
            r["username"] = r["username"].strip().lower()
        # print({x["username"]: x["teams_max"] for x in restrictions["nteams"]})
        return restrictions["nteams"]


    def read_restrictions_csv(self, data_dirname):
        """reads restrictions
        
        Obsolete. Dismissed.
        """
        reader = csv.reader(open(data_dirname / "restrictions.csv", "r"), delimiter=";")
        restrictions = []
        try:
            for row in reader:
                restrictions += [
                    {
                        "cum": int(row[0]),
                        "topics": [int(row[t]) for t in range(1, len(row))],
                    }
                ]

        except csv.Error as e:
            sys.exit("file %s, line %d: %s" % ("/restrictions.csv", reader.line_num, e))

        return restrictions


    def update_and_tighten_restrictions(self, restrictions: list[dict[str, object]], advisors: dict[str, object], teams_per_topic):
        # Left join the restrictions with the information from the Teachers sheet/file
        # It should not be necessary because already done in reading 
        processed = []
        for restriction in restrictions:
            processed.append( restriction )
            # if advisors[restriction["username"]]["teams_max"] < restriction["teams_max"]:                
            #     processed["teams_max"] = advisors[restriction["username"]]["teams_max"]
            #     logging.info(
            #         "Updating advisor {} with teams_max restriction {} to {}".format(
            #             restriction["username"], restriction["teams_max"], advisors[restriction["username"]]["teams_max"]
            #         )
            #     )

            # if advisors[restriction["username"]]["students_max"] < restriction["students_max"]:                
            #     processed["students_max"] = advisors[restriction["username"]]["students_max"]
            #     logging.info(
            #                     "Updating advisor {} with students_max restriction {} to {}".format(
            #                         restriction["username"], restriction["students_max"], advisors[restriction["username"]]["students_max"]
            #                     )
            #                 )
            # Adjust for topics not available
            topics = [t for t in restriction["topics"] if t in teams_per_topic.keys()]
            processed[-1]["topics"] = topics

        return processed



    def type_compliance(self, data_dirname):
        """reads types"""
        reader = csv.reader(open(data_dirname / "types.csv", "r"), delimiter=";")
        valid_prjtypes = {}
        try:
            for row in reader:
                valid_prjtypes[row[0]] = [row[t] for t in range(1, len(row))]
        except csv.Error as e:
            sys.exit("file %s, line %d: %s" % ("/types.csv", reader.line_num, e))
            # return {'biologi': ["alle", "natbidat"],"farmaci": ["alle","farmaci"],"natbidat": ["alle","natbidat"]}
        logging.debug("In students: " + str({x for _, x in self.std_type.items()}))
        logging.debug(
            "In projects: " + str({x["type"] for _, x in self.team_details.items()})
        )
        logging.debug("In types: " + str(valid_prjtypes))

        # check
        for s in self.std_type:
            t = self.std_type[s]

            valid_prjs = [
                x
                for x, item in self.teams_per_topic.items()
                if item[0].type in valid_prjtypes[t]
            ]
            filtered = list(
                filter(
                    lambda x: x in utils.flatten_list_of_lists(self.priorities[s]),
                    valid_prjs,
                )
            )
            if len(filtered) < 1:
                # prob.std_ranks_av[prob.groups[g][0]])
                logging.debug(f"{s} {self.std_type[s]} {valid_prjtypes[t]}")
                logging.debug(
                    f"{sorted(utils.flatten_list_of_lists(self.priorities[s]))} {sorted(valid_prjs)} {filtered}"
                )  # , self.priorities)
                logging.debug(
                    [item[0].type for x, item in self.teams_per_topic.items()]
                )
                logging.debug(self.teams_per_topic.keys())
                # raise utils.TypeComplianceError("Type compliance error: priority list empty after type filtering\n%s" % s)

        return valid_prjtypes

    def add_fake_project(self) -> None:
        """Must occurr before calculating ranks and values"""
        new_id = "Unassigned"
        # Team = namedtuple("Team", ("team_id", "min", "max", "type"))
        letters = list(map(chr, range(ord('a'), ord('z')+1)))
        #letters += list(map(chr, range(ord('A'), ord('Z')+1)))

        #print(self.teams_per_topic)
        # copy the type of the first team
        type = self.teams_per_topic[list(self.teams_per_topic.keys())[0]][0].type

        n = 0
        if new_id not in self.teams_per_topic:
            self.teams_per_topic[new_id] = [utils.Team(letters[n], 0, 5, type)]
        else:
            n = len(self.teams_per_topic[new_id])
            self.teams_per_topic[new_id].append(utils.Team(letters[n], 0, 5, type))

        _id = str(new_id) + letters[n]
        self.team_details[_id] = {
            "ID": new_id,
            "team_id": _id,
            "team": letters[n],
            "title": "Unassigned",
            "size_min": 0,
            "size_max": 5,
            "type": type,
            "prj_id": _id,
            "instit": "IMADA",
            "institute": "IMADA",
            "mini": numpy.nan,
            "wl": numpy.nan,
            "teachers": "Nobody",
            "email": "nobody@sdu.dk",
        }

        for s in self.priorities:
            if (
                self.cml_options.cut_off_type is not None
                and str(self.student_details[s]["stype"])
                == self.cml_options.cut_off_type
            ):
                continue
            if not any([new_id in x for x in self.priorities[s]]):
                self.priorities[s] += [[new_id]]
        # print(json.dumps(self.priorities,indent=4))

        for s in self.student_details:
            if (
                self.cml_options.cut_off_type is not None
                and str(self.student_details[s]["stype"])
                == self.cml_options.cut_off_type
            ):
                continue
            if not any([new_id in x for x in self.student_details[s]["priority_list"]]):
                self.student_details[s]["priority_list"] += [[new_id]]
            # print(self.student_details[s]["priority_list"])

    def add_capacity(self, pre_grouping: bool) -> None:
        """Must occurr before calculating ranks and values"""

        n_stds = len(self.student_details)
        n_groups = len(self.groups)
        n_teams = 0
        for x in self.restrictions:  # self.teams_per_topic.keys():
            n_teams += x["teams_max"]  # len(self.teams_per_topic[p])
        n_places = 0
        for x in self.restrictions:
            n_places += x["students_max"]

        if n_stds > n_places:
            missing_places = n_stds - n_places
            topic_nr = max(map(lambda x: int(x), self.teams_per_topic.keys())) + 1
            for _ in range(missing_places):
                self.add_fake_project() #topic_nr)
        if n_groups > n_teams and pre_grouping:
            missing_teams = n_groups - n_teams + 3
            topic_nr = max(map(lambda x: int(x), self.teams_per_topic.keys())) + 1
            for _ in range(missing_teams):
                self.add_fake_project()
        

    def check_capacity(self, pre_grouping: bool) -> None:
        n_stds = len(self.student_details)
        n_groups = len(self.groups)
        n_teams = 0
        for x in self.restrictions:  # self.teams_per_topic.keys():
            n_teams += x["teams_max"]  # len(self.teams_per_topic[p])
        n_places = 0
        ignore_capacity = False
        for x in self.restrictions:
            if "students_max" in x:
                n_places += x["students_max"]
            else:
                ignore_capacity = True

        logging.info(
            f"Number of students: {n_stds} on number of places available: {n_places}"
        )
        logging.info(
            f"Number of student groups: {n_groups} on number of teams available: {n_teams}"
        )

        if n_stds > n_places and not ignore_capacity:
            raise utils.MissingCapacity(
                "After restrictions, potential places not enough for all students. Ignore if restictions not globally set."
            )
        elif n_groups > n_teams and pre_grouping:
            raise utils.MissingCapacity(
                "After restrictions, no teams enough to cover all groups. Ignore if restrictions not globally set."
            )
        

    def check_tot_capacity(self) -> None:
        capacity = sum([self.team_details[k]["size_max"] for k in self.team_details])
        n_stds = len(self.student_details)
        if capacity < n_stds:
            raise utils.MissingCapacity(
                "Not enough capacity from all projects. A possible workaround could be to include a placeholder project with the needed capacity."
            )
            # file.write(str(len(project_dict)+1)+";;1;"+str(n_stds-capacity)+";"+program+"\n")
            # project_dict[len(project_dict)+1] = n_stds-capacity

    def tighten_student_priorities(self) -> None:
        available = set(self.teams_per_topic)
        
        for s, details in self.student_details.items():
            tightened = []

            for sub_list in details["priority_list"]:
                
                kept = [p for p in sub_list if p in available]
                if kept:
                    tightened.append(kept)
            if tightened != details["priority_list"]:
                utils.data_issue_continue(f"Removed preference {details["priority_list"]} -> {tightened}: ", self.cml_options.execution_mode)
                logging.warning(f"Removed preference {details["priority_list"]} -> {tightened}")
            details["priority_list"] = tightened
            self.priorities[s] = tightened  # keep the alias in sync
        