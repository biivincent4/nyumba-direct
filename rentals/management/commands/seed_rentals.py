"""Demo data: landlords, tenants, an operator and listings with generated photos. Local use only."""
import io
import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

from rbac.models import Role, UserRole
from rentals.models import Profile, Property, PropertyImage

DEMO_PASSWORD = "DemoPass123!"
USERS = [
    ("operator", "Ops", "Admin", "admin"),
    ("landlord1", "Grace", "Wanjiru", "landlord"),
    ("landlord2", "Peter", "Otieno", "landlord"),
    ("tenant1", "Amina", "Hassan", "tenant"),
    ("tenant2", "Brian", "Kiptoo", "tenant"),
]
LISTINGS = [
    ("landlord1", "Bright 2-bedroom apartment in Kilimani with parking", "apartment", 2, 2, 85, 55000, "Nairobi", "Kilimani",
     ["parking", "borehole", "security", "lift"], False),
    ("landlord1", "Spacious 3-bedroom family house in Runda with garden", "house", 3, 3, 220, 150000, "Nairobi", "Runda",
     ["parking", "garden", "security", "borehole"], False),
    ("landlord1", "Furnished studio near Yaya Centre", "studio", 1, 1, 35, 38000, "Nairobi", "Kilimani",
     ["wifi", "security", "lift"], True),
    ("landlord2", "Affordable bedsitter in Roysambu close to Thika Road", "bedsitter", 1, 1, 20, 9000, "Nairobi", "Roysambu",
     ["security", "borehole"], False),
    ("landlord2", "Modern 1-bedroom apartment in Westlands with gym", "apartment", 1, 1, 55, 45000, "Nairobi", "Westlands",
     ["gym", "pool", "parking", "security", "wifi"], True),
    ("landlord2", "4-bedroom townhouse in Nyali, 5 minutes to the beach", "townhouse", 4, 4, 260, 120000, "Mombasa", "Nyali",
     ["parking", "pool", "security", "garden"], False),
]
PALETTE = [(37, 99, 235), (16, 185, 129), (234, 88, 12), (147, 51, 234), (14, 116, 144), (190, 18, 60)]


def fake_photo(label, color):
    img = Image.new("RGB", (960, 640), color)
    d = ImageDraw.Draw(img)
    for i in range(0, 640, 8):  # soft vertical gradient
        shade = tuple(min(255, c + i // 6) for c in color)
        d.rectangle([0, i, 960, i + 8], fill=shade)
    d.polygon([(280, 330), (480, 170), (680, 330)], fill=(255, 255, 255))
    d.rectangle([320, 330, 640, 520], fill=(255, 255, 255))
    d.rectangle([450, 410, 510, 520], fill=color)
    d.text((24, 600), label, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return ContentFile(buf.getvalue())


class Command(BaseCommand):
    help = "Create demo users and published listings with placeholder photos."

    def handle(self, *args, **opts):
        call_command("seed_rbac", verbosity=0)
        User = get_user_model()
        users = {}
        for username, first, last, role in USERS:
            u, _ = User.objects.get_or_create(username=username, defaults={
                "first_name": first, "last_name": last, "email": f"{username}@example.com"})
            u.set_password(DEMO_PASSWORD)
            u.save()
            Profile.objects.get_or_create(user=u, defaults={"phone": f"+2547000000{len(users)}"})
            UserRole.objects.get_or_create(user=u, role=Role.objects.get(name=role))
            users[username] = u
        random.seed(7)
        for i, (owner, title, ptype, beds, baths, size, rent, city, hood, amenities, furnished) in enumerate(LISTINGS):
            if Property.objects.filter(title=title).exists():
                continue
            p = Property.objects.create(
                landlord=users[owner], title=title, property_type=ptype, bedrooms=beds, bathrooms=baths,
                size_sqm=size, rent=Decimal(rent), deposit=Decimal(rent), city=city, neighborhood=hood,
                address=f"{random.randint(1, 200)} {hood} Road, {city}", amenities=amenities, furnished=furnished,
                available_from=date.today() + timedelta(days=7 * i),
                description=(f"Well maintained {ptype} in {hood}, {city}. {beds} bedroom(s) and {baths} bathroom(s), "
                             f"about {size} square metres. Reliable water and electricity, "
                             f"{', '.join(amenities)}. Quiet compound with friendly neighbours, close to shops, "
                             f"schools and public transport. Viewing by appointment through the platform."),
                status=Property.Status.PUBLISHED, ai_score=88, ai_verdict="approve",
                ai_feedback={"engine": "seed", "summary": "Demo listing", "red_flags": [], "suggestions": []},
            )
            for j, room in enumerate(["Living room", "Bedroom", "Kitchen"]):
                img = PropertyImage(property=p, caption=room, order=j)
                img.image.save(f"demo_{p.id}_{j}.jpg", fake_photo(f"{title[:40]} - {room}", PALETTE[(i + j) % len(PALETTE)]), save=True)
        self.stdout.write(self.style.SUCCESS(
            f"Demo ready. Users: {', '.join(users)} (password {DEMO_PASSWORD}). Listings: {Property.objects.count()}"))
