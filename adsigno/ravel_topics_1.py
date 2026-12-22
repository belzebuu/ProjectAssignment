import os
import adsigno.load_data as ld
from optparse import OptionParser
import pandas as pd 
import os
from collections import OrderedDict
import string
import shutil
import json

import logging

logger = logging.getLogger(__name__)

def main():
    usage = "usage: %prog [options] DIRNAME"
    parser = OptionParser(usage)
    (options, args) = parser.parse_args()  # by default it uses sys.argv[1:]

    if not len(args) == 1:
        parser.error("Directory missing")

    dirname = args[0]

    problem = ld.Problem()

    topic_details, teams_per_topic = problem.read_projects(dirname)

    src=os.path.join(dirname,"projects.csv")
    dst=os.path.join(dirname,"projects.csv.bk")
    shutil.copy2(src,dst)

    #DF = pd.DataFrame.from_dict(project_details,orient="index")
    #DF.to_csv(os.path.join(dirname,"projects.csv.bk"),sep=";",index=False)

    """ reads restrictions """
    #restrictions = problem.read_restrictions_json(dirname)
    with open(dirname+"/restrictions.json", "r") as jsonfile:
        restrictions=json.load(jsonfile)
    print({x["username"]:x["teams_max"] for x in restrictions["nteams"]})

    OD = expand_topics(topic_details, teams_per_topic, restrictions)

    DF = pd.DataFrame.from_dict(OD,orient="index")
    DF.to_csv(os.path.join(dirname,"projects.csv"),sep=";",index=False)



def expand_topics(topic_details, restrictions):
    OD=OrderedDict()
    letters = string.ascii_lowercase[:26]
    for (k, topic) in topic_details.items():
        #k = str(topic)+teams_per_topic[topic][0].team_id   
        if type(topic["email"]) is str:
            advisor = topic["email"].split('@')[0]
        else:
            SystemError(f"{topic["email"]} not a string")

        n_teams=0
        for r in restrictions:
            if advisor == r["username"]:                
                n_teams = r["teams_max"] if "teams_max" in r else r["number_of_teams"]
                break
        if n_teams==0:
            logging.warning(f"Topic {k} removed")

        for t in range(n_teams):
            id = str(k)+letters[t]
            team = topic.copy()
            team["team"]=letters[t]
            team["team_id"]=id
            team["topic_id"]=topic["topic_id"]
            team["advisor_username"]=advisor
            OD[id]=team

    return OD


if __name__ == "__main__":
    main()
