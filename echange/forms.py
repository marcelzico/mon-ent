from django import forms
from django.db import models

# IMPORTANT: Adjust this import path to where your Unite and Chapter models are defined.
try:
    from lecon.models import Unite, Chapter
except ImportError:
    # Define dummy classes if import fails (runtime error will occur during validation)
    print("WARNING: Could not import Unite and Chapter models for forms. "
          "Ensure they are correctly defined and importable.")
    class Unite(models.Model):
        LEVEL_CHOICES = [('', 'Choisir niveau'), ('paces', 'PACES'), ('2ème année', '2ème année'), ('3ème année', '3ème année'), ('4ème année', '4ème année'), ('5ème année', '5ème année'), ('6ème année', '6ème année'), ('Prépa IQ', 'Prépa IQ'), ('Autre', 'Autre'),]
        title = models.CharField(max_length=200)
        level = models.CharField(("Niveau"), max_length=50, choices=LEVEL_CHOICES, default="4ème année")
        class Meta:
            abstract = True
            
    class Chapter(models.Model):
        unite = models.ForeignKey(Unite, on_delete=models.CASCADE, related_name='chapters', verbose_name="Unité d'Enseignement")
        title = models.CharField(max_length=200)
        class Meta:
            abstract = True

from .models import SharedItem # Import SharedItem from within the same app
from django.contrib.auth import get_user_model
from django.conf import settings

User = get_user_model()

# --- Custom Widget for Multiple File Inputs ---
class MultipleFileInput(forms.widgets.ClearableFileInput):
    template_name = 'django/forms/widgets/clearable_file_input.html'

    def render(self, name, value, attrs=None, renderer=None):
        attrs = attrs or {}
        attrs['multiple'] = 'multiple'
        return super().render(name, value, attrs, renderer)

# --- The main form ---
class LessonExchangeForm(forms.Form):
    # Accessing LEVEL_CHOICES directly from the imported Unite model
    LEVEL_CHOICES = Unite.LEVEL_CHOICES

    item_type = forms.ChoiceField(
        choices=SharedItem.ItemType.choices,
        widget=forms.RadioSelect(attrs={'class': 'form-check-input', 'id': 'id_item_type'}),
        initial=SharedItem.ItemType.FILE,
        label='Type of Item'
    )
    
    # --- Updated fields for hierarchical selection ---
    level = forms.ChoiceField(
        choices=LEVEL_CHOICES,
        widget=forms.Select(attrs={'class': 'form-control', 'id': 'id_level'}), # JS ID
        label='Academic Level',
        required=True 
    )
    unite = forms.ModelChoiceField(
        queryset=Unite.objects.none(), # Initially empty queryset
        widget=forms.Select(attrs={'class': 'form-control', 'id': 'id_unite'}), # JS ID
        label='Subject (Unité d\'enseignement)',
        required=False # Make optional for now
    )
    chapter = forms.ModelChoiceField(
        queryset=Chapter.objects.none(), # Initially empty queryset
        widget=forms.Select(attrs={'class': 'form-control', 'id': 'id_chapter'}), # JS ID
        label='Chapter',
        required=False # Make optional
    )

    files_and_images = forms.FileField(
        widget=MultipleFileInput(attrs={
            'class': 'form-control',
            'accept': '.docx,.pptx,.pdf,.jpg,.jpeg,.png,.gif,.bmp,.webp',
        }),
        label='Upload Files and/or Images',
        help_text=f'You can upload multiple files (Word, PPT, PDF, etc.) and images (JPG, PNG, etc.). Maximum size per item: {SharedItem.MAX_SIZE_MB}MB.',
        required=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # --- Handling initial data for editing ---
        instance = kwargs.get('instance')
        if instance:
            self.fields['level'].initial = instance.level
            # Set initial for unite and chapter based on instance, and update querysets
            if instance.unite:
                # Ensure the queryset for unite includes the initial unite value
                self.fields['unite'].queryset = Unite.objects.filter(level=instance.level)
                self.fields['unite'].initial = instance.unite
            if instance.chapter:
                # Ensure the queryset for chapter includes the initial chapter value
                self.fields['chapter'].queryset = Chapter.objects.filter(unite=instance.unite)
                self.fields['chapter'].initial = instance.chapter

        # --- Initial population of querysets on GET requests or during form initialization ---
        initial_level = self.initial.get('level')
        
        if initial_level and initial_level != '': # Check if not the placeholder option
            try:
                self.fields['unite'].queryset = Unite.objects.filter(level=initial_level)
                initial_unite = self.initial.get('unite')
                if initial_unite:
                    if self.fields['unite'].queryset.filter(pk=initial_unite.pk).exists():
                        self.fields['unite'].initial = initial_unite
                        self.fields['chapter'].queryset = Chapter.objects.filter(unite=initial_unite)
                        initial_chapter = self.initial.get('chapter')
                        if initial_chapter:
                            if self.fields['chapter'].queryset.filter(pk=initial_chapter.pk).exists():
                                self.fields['chapter'].initial = initial_chapter
            except Unite.DoesNotExist:
                pass # Handle case if initial 'unite' or 'level' doesn't exist in DB
            except Chapter.DoesNotExist:
                pass


    def clean_files_and_images(self):
        uploaded_items = self.files.getlist('files_and_images')
        
        if not uploaded_items:
            raise forms.ValidationError("Please upload at least one file or image.")

        all_allowed_extensions = SharedItem.ALLOWED_FILE_EXTENSIONS + SharedItem.ALLOWED_IMAGE_EXTENSIONS
        
        cleaned_files = []
        
        for uploaded_file in uploaded_items:
            file_extension = '.' + uploaded_file.name.split('.')[-1].lower()
            
            if file_extension not in all_allowed_extensions:
                raise forms.ValidationError(
                    f'File "{uploaded_file.name}" has an unsupported extension ({file_extension}). '
                    f'Allowed types: {", ".join(all_allowed_extensions)}'
                )
            
            if uploaded_file.size > SharedItem.MAX_SIZE_BYTES:
                raise forms.ValidationError(
                    f'File "{uploaded_file.name}" exceeds the {SharedItem.MAX_SIZE_MB}MB limit.'
                )
            
            cleaned_files.append(uploaded_file)

        return cleaned_files

    def clean(self):
        cleaned_data = super().clean()
        item_type = cleaned_data.get('item_type')
        files_and_images = cleaned_data.get('files_and_images')
        level = cleaned_data.get('level')
        unite = cleaned_data.get('unite')
        chapter = cleaned_data.get('chapter')

        # --- Hierarchy Validation ---
        if not level or level == '': # Check if level was selected (not the empty placeholder)
            self.add_error('level', "Please select an Academic Level.")
        
        if unite and level and unite.level != level:
            self.add_error('unite', "The selected Subject (Unité) does not belong to the selected Academic Level.")
        
        if chapter and (not unite or chapter.unite != unite):
            self.add_error('chapter', "The selected chapter does not belong to the selected Subject (Unité).")
        
        # --- Cross-type Validation for files ---
        if files_and_images:
            for f in files_and_images:
                extension = '.' + f.name.split('.')[-1].lower()
                if item_type == SharedItem.ItemType.IMAGE and extension not in SharedItem.ALLOWED_IMAGE_EXTENSIONS:
                    self.add_error('files_and_images', f'Item "{f.name}" is not an allowed image file for the selected item type. Allowed: {", ".join(SharedItem.ALLOWED_IMAGE_EXTENSIONS)}')
                if item_type == SharedItem.ItemType.FILE and extension not in SharedItem.ALLOWED_FILE_EXTENSIONS:
                    self.add_error('files_and_images', f'Item "{f.name}" is not an allowed document file for the selected item type. Allowed: {", ".join(SharedItem.ALLOWED_FILE_EXTENSIONS)}')
        
        return cleaned_data
    
