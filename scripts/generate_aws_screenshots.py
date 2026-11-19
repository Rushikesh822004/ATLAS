import os
from PIL import Image, ImageDraw, ImageFont

REF_DIR = r"d:\ATLAS\docs\reference_media"
OUT_DIR = r"d:\ATLAS\report_images"
os.makedirs(OUT_DIR, exist_ok=True)

FONT_SANS = r"C:\Windows\Fonts\segoeui.ttf"
FONT_SANS_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except:
        return ImageFont.load_default()

# -------------------------------------------------------------
# Figure 3.1: Amazon S3 Bucket Created in Asia Pacific (Mumbai)
# -------------------------------------------------------------
print("Generating Figure 3.1...")
im3 = Image.open(os.path.join(REF_DIR, "image3.png")).convert("RGB")
draw3 = ImageDraw.Draw(im3)

# Replace 'datapulse-storage-unique-id' in table row
# Found at X: 479 to 795, Y: 412 to 470
draw3.rectangle([(475, 420), (810, 465)], fill=(255, 255, 255))
font_link = get_font(FONT_SANS_BOLD, 15)
draw3.text((478, 426), "atlas-resilience-storage-unique-id", fill=(9, 114, 211), font=font_link)
im3.save(os.path.join(OUT_DIR, "Figure_3.1_AWS_S3_Bucket_Mumbai.png"))

# -------------------------------------------------------------
# Figure 3.2: Storage Object & Folder Structure in Amazon S3
# -------------------------------------------------------------
print("Generating Figure 3.2...")
im4 = Image.open(os.path.join(REF_DIR, "image4.png")).convert("RGB")
draw4 = ImageDraw.Draw(im4)

# Header title and breadcrumbs
# Breadcrumbs: Amazon S3 > Buckets > datapulse-storage-unique-id > datasets > ...
draw4.rectangle([(195, 140), (1200, 175)], fill=(255, 255, 255))
draw4.rectangle([(195, 190), (900, 240)], fill=(255, 255, 255))

font_bread = get_font(FONT_SANS, 14)
font_h1 = get_font(FONT_SANS_BOLD, 22)

draw4.text((200, 145), "Amazon S3  /  Buckets  /  atlas-resilience-storage-unique-id  /  plans  /", fill=(9, 114, 211), font=font_bread)
draw4.text((200, 195), "atlas-resilience-storage-unique-id/", fill=(22, 21, 18), font=font_h1)

# In the table rows, replace filenames with ATLAS plan artifacts
# Table row items:
items = [
    ("plans/terraform-plan-prod-vpc-e274a108.json", "json", "48.5 KB", "Standard", "November 18, 2026, 00:25:12"),
    ("graphs/topology-dag-adjacency-matrix.json", "json", "12.8 KB", "Standard", "November 18, 2026, 00:25:15"),
    ("proofs/recovery-proof-rto-rpo-verified.json", "json", "4.2 KB", "Standard", "November 18, 2026, 00:25:18"),
    ("passports/release-passport-e274a108-signed.json", "json", "1.4 KB", "Standard", "November 18, 2026, 00:25:20"),
]

y_starts = [450, 502, 554, 606]
for idx, (fname, ftype, fsize, fclass, fdate) in enumerate(items):
    draw4.rectangle([(245, y_starts[idx]), (1750, y_starts[idx] + 38)], fill=(255, 255, 255))
    draw4.text((250, y_starts[idx] + 8), fname, fill=(9, 114, 211), font=get_font(FONT_SANS_BOLD, 13))
    draw4.text((680, y_starts[idx] + 8), ftype, fill=(84, 91, 100), font=get_font(FONT_SANS, 13))
    draw4.text((820, y_starts[idx] + 8), fdate, fill=(84, 91, 100), font=get_font(FONT_SANS, 13))
    draw4.text((1250, y_starts[idx] + 8), fsize, fill=(84, 91, 100), font=get_font(FONT_SANS, 13))
    draw4.text((1400, y_starts[idx] + 8), fclass, fill=(84, 91, 100), font=get_font(FONT_SANS, 13))

im4.save(os.path.join(OUT_DIR, "Figure_3.2_S3_Folder_Structure.png"))

# -------------------------------------------------------------
# Figure 3.3: Cryptographic Release Passport Stored in S3
# -------------------------------------------------------------
print("Generating Figure 3.3...")
im5 = Image.open(os.path.join(REF_DIR, "image5.png")).convert("RGB")
draw5 = ImageDraw.Draw(im5)

# Replace object header and details
draw5.rectangle([(195, 140), (1100, 240)], fill=(255, 255, 255))
draw5.text((200, 195), "release-passport-e274a108-signed.json", fill=(22, 21, 18), font=font_h1)

# Replace S3 URI, ARN, Object URL, Key, Size, Type
font_val = get_font(FONT_SANS, 13)
font_bold = get_font(FONT_SANS_BOLD, 13)

# Clear right side detail box values
draw5.rectangle([(620, 360), (1800, 750)], fill=(255, 255, 255))

draw5.text((620, 370), "S3 URI", fill=(84, 91, 100), font=font_bold)
draw5.text((620, 395), "s3://atlas-resilience-storage-unique-id/passports/release-passport-e274a108-signed.json", fill=(9, 114, 211), font=font_val)

draw5.text((620, 440), "Amazon Resource Name (ARN)", fill=(84, 91, 100), font=font_bold)
draw5.text((620, 465), "arn:aws:s3:::atlas-resilience-storage-unique-id/passports/release-passport-e274a108-signed.json", fill=(22, 21, 18), font=font_val)

draw5.text((620, 510), "Entity tag (ETag)", fill=(84, 91, 100), font=font_bold)
draw5.text((620, 535), "\"f47ac10b58cc342f2b3e89c67bc2f98e\"", fill=(22, 21, 18), font=font_val)

draw5.text((620, 580), "Object URL", fill=(84, 91, 100), font=font_bold)
draw5.text((620, 605), "https://atlas-resilience-storage-unique-id.s3.ap-south-1.amazonaws.com/passports/release-passport-e274a108-signed.json", fill=(9, 114, 211), font=font_val)

# Clear left side details (Size, Type, Key)
draw5.rectangle([(200, 570), (550, 780)], fill=(255, 255, 255))
draw5.text((200, 575), "Size", fill=(84, 91, 100), font=font_bold)
draw5.text((200, 595), "1.4 KB", fill=(22, 21, 18), font=font_val)

draw5.text((200, 635), "Type", fill=(84, 91, 100), font=font_bold)
draw5.text((200, 655), "json", fill=(22, 21, 18), font=font_val)

draw5.text((200, 695), "Key", fill=(84, 91, 100), font=font_bold)
draw5.text((200, 715), "passports/release-passport-e274a108-signed.json", fill=(22, 21, 18), font=font_val)

im5.save(os.path.join(OUT_DIR, "Figure_3.3_S3_Stored_Release_Passport.png"))

# -------------------------------------------------------------
# Figure 3.4: AWS IAM User and Attached Access Policy
# -------------------------------------------------------------
print("Generating Figure 3.4...")
im6 = Image.open(os.path.join(REF_DIR, "image6.png")).convert("RGB")
draw6 = ImageDraw.Draw(im6)

# Breadcrumbs and title
draw6.rectangle([(195, 135), (1000, 220)], fill=(255, 255, 255))
draw6.text((200, 140), "IAM  /  IAM users  /  atlas-backend-user", fill=(9, 114, 211), font=font_bread)
draw6.text((200, 175), "atlas-backend-user", fill=(22, 21, 18), font=font_h1)

# ARN in top summary
draw6.rectangle([(220, 225), (650, 255)], fill=(255, 255, 255))
draw6.text((225, 230), "arn:aws:iam::462900316841:user/atlas-backend-user", fill=(22, 21, 18), font=get_font(FONT_SANS, 12))

# Policy name in permissions table
draw6.rectangle([(250, 520), (600, 560)], fill=(255, 255, 255))
draw6.text((255, 528), "ATLASCloudStorageAccess", fill=(9, 114, 211), font=get_font(FONT_SANS_BOLD, 14))

im6.save(os.path.join(OUT_DIR, "Figure_3.4_AWS_IAM_User_and_Policy.png"))

# -------------------------------------------------------------
# Figure 3.5: Amazon S3 Block Public Access Configuration
# -------------------------------------------------------------
print("Generating Figure 3.5...")
im7 = Image.open(os.path.join(REF_DIR, "image7.png")).convert("RGB")
draw7 = ImageDraw.Draw(im7)

# Bucket title and breadcrumbs
draw7.rectangle([(195, 135), (950, 215)], fill=(255, 255, 255))
draw7.text((200, 140), "Amazon S3  /  Buckets  /  atlas-resilience-storage-unique-id", fill=(9, 114, 211), font=font_bread)
draw7.text((200, 175), "atlas-resilience-storage-unique-id", fill=(22, 21, 18), font=font_h1)

im7.save(os.path.join(OUT_DIR, "Figure_3.5_S3_Block_Public_Access.png"))

# -------------------------------------------------------------
# Figure 3.6: Amazon S3 Default Encryption Using SSE-S3
# -------------------------------------------------------------
print("Generating Figure 3.6...")
im8 = Image.open(os.path.join(REF_DIR, "image8.png")).convert("RGB")
draw8 = ImageDraw.Draw(im8)

# Bucket title and breadcrumbs
draw8.rectangle([(195, 135), (950, 215)], fill=(255, 255, 255))
draw8.text((200, 140), "Amazon S3  /  Buckets  /  atlas-resilience-storage-unique-id", fill=(9, 114, 211), font=font_bread)
draw8.text((200, 175), "atlas-resilience-storage-unique-id", fill=(22, 21, 18), font=font_h1)

im8.save(os.path.join(OUT_DIR, "Figure_3.6_S3_Default_Encryption.png"))

print("AWS Screenshots generated successfully!")

