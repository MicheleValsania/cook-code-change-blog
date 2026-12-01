# Cook Code Change Blog

A minimalist blog exploring the connections between cooking, coding, and change.

## Features
- Minimalist design focused on text.
- Navigation by categories (`Cook`, `Code`, `Change`) and tags.
- Post management with Django.

## Installation

```bash
git clone https://github.com/MicheleValsania/cook-code-change-blog.git
cd cook-code-change-blog
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cd cookcodechange
cp .env.example .env        # puis remplir les valeurs (DJANGO_DEBUG=1 en local)
python manage.py migrate
python manage.py test
python manage.py runserver
```

## Configuration

Toutes les valeurs sensibles (clé secrète Django, token Instagram, hôtes autorisés)
sont lues depuis les variables d'environnement. Voir `cookcodechange/.env.example`.
Le fichier `.env` ne doit jamais être commité.
