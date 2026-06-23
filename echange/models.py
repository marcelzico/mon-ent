# lesson_exchange/models.py

from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import FileExtensionValidator, ValidationError
from django.conf import settings
from django.urls import reverse
from utilisateur.models import User 

# IMPORTANT: Adjust this import path to where your Unite and Chapter models are defined.
# If they are in the INSTALLED_APPS with lesson_exchange and in the same app,
# you would not need this import. Assuming they are in a 'units' app for this example.
try:
    from lecon.models import Unite, Chapter
except ImportError:
    # Fallback for testing or if they are not in a separate app (e.g., defined in main project urls.py)
    # This fallback assumes you can access them somehow, in a real project you MUST have a correct import.
    # For demonstration purposes, if you can't import them, the code will fail at runtime.
    print("WARNING: Could not import Unite and Chapter models from an external app. "
          "Ensure they are correctly defined and importable.")
    # Define dummy classes to avoid immediate NameError if import fails, but will cause runtime errors later.
    class Unite(models.Model):
        LEVEL_CHOICES = [
                          ('', 'Choisir niveau'), 
                          ('paces', 'PACES'), 
                          ('2ème année', '2ème année'), 
                          ('3ème année', '3ème année'), 
                          ('4ème année', '4ème année'), 
                          ('5ème année', '5ème année'), 
                          ('6ème année', '6ème année'), 
                          ('Prépa IQ', 'Prépa IQ'), 
                          ('Autre', 'Autre'),
                        ]
        
        title = models.CharField(max_length=200)
        level = models.CharField(("Niveau"), max_length=50, choices=LEVEL_CHOICES, default="4ème année")
        # Add other fields if needed for the dummy class to work with validation later
        class Meta:
            abstract = True # Make it abstract if not really a DB model
            
    class Chapter(models.Model):
        unite = models.ForeignKey(Unite, on_delete=models.CASCADE, related_name='chapters', verbose_name="Unité d'Enseignement")
        title = models.CharField(max_length=200)
        class Meta:
            abstract = True
    

# --- Custom File Size Validator Function ---
def validate_file_size(value):
    MAX_SIZE_MB = 100
    max_size_bytes = MAX_SIZE_MB * 1024 * 1024
    if value.size > max_size_bytes:
        # Use ValidationError which is part of django.core.validators
        raise ValidationError(f"The maximum file size is {max_size_bytes / (1024 * 1024):.0f}MB.")

# Helper function to determine upload path for files and images
def get_upload_path(instance, filename):
    image_extensions = ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp']
    file_extensions = ['.docx', '.pptx', '.pdf'] # Ensure compatibility with validator

    extension = '.' + filename.split('.')[-1].lower() # Add dot for comparison

    if extension in image_extensions:
        file_type = 'images'
    elif extension in file_extensions:
        file_type = 'files'
    else:
        file_type = 'other'

    username = instance.uploaded_by.username if instance.uploaded_by else 'anonymous'
    
    return f'lesson_exchange/{username}/{file_type}/{filename}'


# --- Modified SharedItem Model ---

class SharedItem(models.Model):
    # Define these extensions to match your validators precisely
    ALLOWED_FILE_EXTENSIONS = ['.docx', '.pptx', '.pdf'] 
    ALLOWED_IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp']
    MAX_SIZE_MB = 100
    MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024

    class ItemType(models.TextChoices):
        FILE = 'FILE', 'File'
        IMAGE = 'IMAGE', 'Image'

    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='shared_items',
        verbose_name='Uploaded By'
    )
    item_type = models.CharField(
        max_length=5,
        choices=ItemType.choices,
        verbose_name='Item Type'
    )
    
    # --- Updated fields for hierarchical selection ---
    # Use CharField for Level, matching Unite's choices
    level = models.CharField(
        max_length=50, 
        choices=Unite.LEVEL_CHOICES, # USE CHOICES FROM EXTERNAL UNITE MODEL
        default='4ème année', # Default if needed, or None/blank=True
        verbose_name="Niveau d'etude"
    )
    # ForeignKey to Unite (acting as Subject)
    unite = models.ForeignKey(
        Unite, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='shared_items',
        verbose_name='Subject (Unité d\'enseignement)' # Clarify role
    )
    # ForeignKey to Chapter
    chapter = models.ForeignKey(
        Chapter, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='shared_items',
        verbose_name='Chapter'
    )
    
    shared_content = models.FileField(
        upload_to=get_upload_path,
        validators=[
            FileExtensionValidator(ALLOWED_FILE_EXTENSIONS + ALLOWED_IMAGE_EXTENSIONS),
            validate_file_size, # Use our custom validator
        ],
        verbose_name='File or Image'
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        user_str = self.uploaded_by.username if self.uploaded_by else 'Anonymous'
        unite_str = self.unite.title if self.unite else 'N/A'
        return f"{self.get_item_type_display()} - {unite_str} by {user_str}"

    def is_image(self):
        return self.item_type == self.ItemType.IMAGE

    def is_file(self):
        return self.item_type == self.ItemType.FILE

    def clean(self):
        super().clean()
        if self.shared_content:
            filename = self.shared_content.name
            extension = '.' + filename.split('.')[-1].lower()
            
            if self.item_type == self.ItemType.IMAGE and extension not in self.ALLOWED_IMAGE_EXTENSIONS:
                raise models.ValidationError(
                    f"Invalid image file type. You selected 'Image' but uploaded a {extension} file. "
                    f"Allowed image types are: {', '.join(self.ALLOWED_IMAGE_EXTENSIONS)}"
                )
            elif self.item_type == self.ItemType.FILE and extension not in self.ALLOWED_FILE_EXTENSIONS:
                raise models.ValidationError(
                    f"Invalid file type. You selected 'File' but uploaded a {extension} file. "
                    f"Allowed file types are: {', '.join(self.ALLOWED_FILE_EXTENSIONS)}"
                )
            
            if self.shared_content.size > self.MAX_SIZE_BYTES:
                raise models.ValidationError(
                    f"File size exceeds the limit of {self.MAX_SIZE_MB}MB."
                )
        
        # --- Hierarchy Validation ---
        # Ensure level is not the empty placeholder if required
        # Note: Unite.LEVEL_CHOICES has '' as the first option value.
        if not self.level or self.level == '': 
             raise models.ValidationError("Please select an Academic Level.")
        
        # Check if selected Unite belongs to the selected Level
        if self.unite and self.level and self.unite.level != self.level:
             raise models.ValidationError("The selected Subject (Unité) does not belong to the selected Academic Level.")
        
        # Check if selected Chapter belongs to the selected Unite
        if self.chapter and (not self.unite or self.chapter.unite != self.unite):
            raise models.ValidationError("The selected chapter does not belong to the selected Subject (Unité).")
        

