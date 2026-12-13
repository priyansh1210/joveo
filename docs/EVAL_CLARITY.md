# Clarity check eval (gemini-3.6-flash)

**20/20 correct** on labelled cases (100%). Borderline cases are shown but not scored. Run: `python evals/clarity_eval.py`.

| Request | Label | Agent said | | First question asked | Time |
|---|---|---|---|---|---|
| Data Analyst, Bangalore | clear | clear | ✅ |  | 25.8s |
| Registered Nurse, Manchester | clear | clear | ✅ |  | 10.0s |
| Senior Java Developer, Pune | clear | clear | ✅ |  | 9.7s |
| Civil Engineer, Houston | clear | clear | ✅ |  | 10.2s |
| Accountant, Sydney | clear | clear | ✅ |  | 9.4s |
| Frontend Developer (React), Berlin | clear | clear | ✅ |  | 15.8s |
| Product Manager, San Francisco | clear | clear | ✅ |  | 9.8s |
| Pharmacist, Toronto | clear | clear | ✅ |  | 9.7s |
| UX Designer, Amsterdam | clear | clear | ✅ |  | 16.8s |
| Primary School Teacher, Leeds | clear | clear | ✅ |  | 7.0s |
| Engineer, Texas | ambiguous | ambiguous | ✅ | Which specific engineering discipline are you hiring for (e.g., Software, Civil, Mechanical, Electrical)? | 15.6s |
| Engineer | ambiguous | ambiguous | ✅ | Which specific engineering discipline are you hiring for (e.g., Software Engineer, Mechanical Engineer, Civil Engineer)? | 3.5s |
| Data Scientist | ambiguous | ambiguous | ✅ | Which city, region, or work mode (e.g., Remote - US, London, San Francisco) are you hiring for? | 8.8s |
| Manager, London | ambiguous | ambiguous | ✅ | Which specific type of Manager role are you recruiting for (e.g., Product Manager, Engineering Manager, Sales Manager, or Operations Manager)? | 10.2s |
| Analyst, New York | ambiguous | ambiguous | ✅ | Which specific analyst role are you targeting (e.g., Data Analyst, Financial Analyst, or Business Analyst)? | 17.2s |
| Designer, Berlin | ambiguous | ambiguous | ✅ | Which specific design role are you hiring for (e.g., UI/UX Designer, Product Designer, Graphic Designer, or Brand Designer)? | 5.0s |
| Developer, Springfield | ambiguous | ambiguous | ✅ | Which specific developer role are you focusing on (e.g., Software Engineer, Frontend Web Developer, Mobile Developer)? | 18.6s |
| Technician, Ohio | ambiguous | ambiguous | ✅ | Which type of technician are you targeting (e.g., IT Support Technician, HVAC/Facilities Technician, Lab/Medical Technician, or Industrial Maintenance Technician)? | 5.7s |
| Consultant, India | ambiguous | ambiguous | ✅ | Which specific domain of consulting are you looking for (e.g., Management Consultant, IT/Software Consultant, or Financial Consultant)? | 6.0s |
| good jobs near me | ambiguous | ambiguous | ✅ | Which specific job role or job family are you hiring for (e.g., Software Engineer, Data Analyst, Account Executive)? | 7.5s |
| Truck Driver, Ohio | borderline | ambiguous | — | Which specific metro area in Ohio are you targeting (e.g., Columbus, Cleveland, or Cincinnati), or would you prefer a state-wide aggregate? | 10.8s |
| Nurse, Paris | borderline | clear | — |  | 10.6s |
| Software Engineer, remote | borderline | ambiguous | — | Which location or country should the remote Software Engineer role be based in (e.g., United States, United Kingdom, or Worldwide)? | 23.6s |
