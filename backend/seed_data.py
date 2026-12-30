"""Seed the CMS with the current SympoLab website content.
Run from backend/: python seed_data.py
Existing resources are left untouched; remove records manually before reseeding.
"""
from sqlalchemy import select
from main import CMSItem, SessionLocal

SEED = {
 "services": [
  {"slug":"web-application-development","no":"01","title":"Web Application Development","short_description":"Purpose-built web platforms that make complex workflows feel simple, fast and intuitive.","description":"We build custom web platforms, portals and commerce experiences around the way your business works.","features":["Business platforms","Custom portals","E-commerce"],"technologies":["React","FastAPI","PostgreSQL"],"is_published":True,"sort_order":1},
  {"slug":"software-erp-solutions","no":"02","title":"Software & ERP Solutions","short_description":"Connected systems that bring your operations, people and information into one clear workflow.","description":"Bring teams, operations and business information together with software tailored to your processes.","features":["ERP systems","Management tools","Automation"],"technologies":["Python","PostgreSQL","REST API"],"is_published":True,"sort_order":2},
  {"slug":"api-backend-engineering","no":"03","title":"API & Backend Engineering","short_description":"Reliable foundations, thoughtful data models and APIs designed to grow with your product.","description":"Secure, maintainable backend systems and integrations designed for reliability and scale.","features":["REST APIs","Database design","Integrations"],"technologies":["FastAPI","PostgreSQL","Docker"],"is_published":True,"sort_order":3},
  {"slug":"mobile-app-development","no":"04","title":"Mobile App Development","short_description":"Useful mobile experiences that keep your services close to the people who need them.","description":"Mobile experiences that make your service accessible wherever your customers are.","features":["Android","iOS","Cross-platform"],"technologies":["React Native","Flutter"],"is_published":True,"sort_order":4},
  {"slug":"ui-ux-design","no":"05","title":"UI/UX Design","short_description":"Clear, accessible interfaces shaped around real users, real tasks and measurable goals.","description":"Research-led product design, prototyping and design systems focused on usability.","features":["Product design","Prototyping","Design systems"],"technologies":["Figma","Design systems"],"is_published":True,"sort_order":5},
  {"slug":"it-consultancy","no":"06","title":"IT Consultancy","short_description":"Practical technical guidance to help you choose the right tools, architecture and next steps.","description":"Technology strategy and architecture guidance grounded in your goals and constraints.","features":["Tech strategy","Architecture","Digital transformation"],"technologies":[],"is_published":True,"sort_order":6}
 ],
 "process_steps": [
  {"no":"01","title":"Understand","subtitle":"Requirement analysis","description":"We listen, ask the right questions and understand the people, problems and outcomes behind your idea.","is_published":True,"sort_order":1},
  {"no":"02","title":"Plan","subtitle":"Scope & strategy","description":"We define priorities, map the experience and agree on a realistic scope, timeline and delivery plan.","is_published":True,"sort_order":2},
  {"no":"03","title":"Build","subtitle":"Design & engineering","description":"We turn the plan into a working product through focused design, development and regular collaboration.","is_published":True,"sort_order":3},
  {"no":"04","title":"Test","subtitle":"Quality assurance","description":"We test key journeys, resolve issues and refine the details before your product goes live.","is_published":True,"sort_order":4},
  {"no":"05","title":"Improve","subtitle":"Launch & updates","description":"After launch, we help monitor, maintain and improve the product as your needs evolve.","is_published":True,"sort_order":5}
 ],
 "contact_settings":[{"company_name":"SympoLab","tagline":"Products. Services. Growth.","email":"sympolab@gmail.com","whatsapp":"","address":"Bangladesh · Working worldwide","github":"https://github.com/Sympolab","linkedin":"https://www.linkedin.com/company/sympolab/home/","is_published":True}],
 "blocks":[
  {"block_key":"home_hero","section_key":"home","label":"SOFTWARE DEVELOPMENT & DIGITAL SOLUTIONS","title":"We turn complex ideas into","subtitle":"clear digital experiences.","description":"We design and engineer thoughtful software that helps businesses work smarter, serve people better and move forward with confidence.","is_published":True,"sort_order":0},
  {"block_key":"about_heading","section_key":"about","title":"We believe good engineering is","subtitle":"a human thing.","is_published":True,"sort_order":0},
  {"block_key":"about_who","section_key":"about","label":"01 / WHO WE ARE","title":"A small team with a thoughtful approach.","description":"We are a growing software team bringing together design thinking and practical engineering to solve meaningful problems. We work closely with clients and treat every project as a partnership.","is_published":True,"sort_order":1},
  {"block_key":"about_philosophy","section_key":"about","label":"02 / OUR PHILOSOPHY","title":"Useful beats complicated.","description":"We believe the best technology feels simple to use, solves a real problem and creates value long after launch.","is_published":True,"sort_order":2},
  {"block_key":"about_engineering","section_key":"about","label":"03 / ENGINEERING MINDSET","title":"Build with care. Think long term.","description":"We value readable code, sensible architecture, security, testing and maintainability, not shortcuts that create tomorrow's problems.","is_published":True,"sort_order":3},
  {"block_key":"about_technology","section_key":"about","label":"04 / OUR APPROACH TO TECHNOLOGY","title":"Choose the right tool for the job.","description":"We stay curious about modern tools, but technology is never the goal by itself. We choose solutions based on your users, needs and future plans.","is_published":True,"sort_order":4},
  {"block_key":"about_mission","section_key":"about","label":"05 / OUR MISSION","title":"Make useful technology accessible.","description":"Our mission is to turn real-world challenges into thoughtful, dependable digital products that help people and organizations move forward.","is_published":True,"sort_order":5},
  {"block_key":"about_vision","section_key":"about","label":"06 / OUR VISION","title":"A future where technology works for people.","description":"We aim to be a trusted technology partner known for building human-centered products, dependable systems and lasting relationships.","is_published":True,"sort_order":6},
  {"block_key":"about_why_choose_us","section_key":"about","label":"07 / WHY CHOOSE US","title":"A thoughtful partner from idea to impact.","description":"You work directly with a team that values clear communication, practical decisions, transparent collaboration and long-term product quality.","is_published":True,"sort_order":7},
 ],
 "sections":[{"section_key":"home","title":"Home","is_published":True,"sort_order":1},{"section_key":"services","title":"Services","is_published":True,"sort_order":2},{"section_key":"projects","title":"Projects","is_published":True,"sort_order":3},{"section_key":"process","title":"How We Work","is_published":True,"sort_order":4},{"section_key":"about","title":"About Us","is_published":True,"sort_order":5},{"section_key":"contact","title":"Contact Us","is_published":True,"sort_order":6}]
}
IDENTITY_FIELDS = {
 "sections": "section_key",
 "blocks": "block_key",
 "services": "slug",
 "process_steps": "no",
}

def seed(db):
 """Insert missing starter records without overwriting administrator content."""
 for resource, records in SEED.items():
  existing = db.scalars(select(CMSItem).where(CMSItem.resource == resource)).all()
  if resource == "contact_settings" and existing:
   continue  # This collection is a singleton; never create a competing settings row.
  identity_field = IDENTITY_FIELDS.get(resource)
  existing_keys = {
   (row.data or {}).get(identity_field)
   for row in existing
   if identity_field and (row.data or {}).get(identity_field)
  }
  for item in records:
   identity = item.get(identity_field) if identity_field else None
   if identity is not None and identity in existing_keys:
    continue
   data = dict(item)
   if resource == "sections":
    # Insert newly introduced built-in sections at their intended rank,
    # shifting existing custom sections without overwriting their content.
    rank = int(data.get("sort_order") or len(existing) + 1)
    for row in sorted(existing, key=lambda r: int((r.data or {}).get("sort_order") or 999999), reverse=True):
     row_data = dict(row.data or {})
     if int(row_data.get("sort_order") or 999999) >= rank:
      row_data["sort_order"] = int(row_data.get("sort_order") or rank) + 1
      row.data = row_data
    new_row = CMSItem(resource=resource, data=data)
    db.add(new_row)
    db.flush()
    existing.append(new_row)
   else:
    db.add(CMSItem(resource=resource, data=data))
   if identity is not None:
    existing_keys.add(identity)
 db.commit()

if __name__ == "__main__":
 with SessionLocal() as db:
  seed(db)
 print("SympoLab starter content seeded.")
