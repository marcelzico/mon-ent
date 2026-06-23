# lesson_exchange/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.db import transaction
from django.http import JsonResponse
from .forms import LessonExchangeForm
from django.db import models

# IMPORTANT: Adjust this import path to where your Unite and Chapter models are defined.
try:
    from lecon.models import Unite, Chapter
except ImportError:
    print("WARNING: Could not import Unite and Chapter models for views. "
          "Ensure they are correctly defined and importable.")
    # Dummy classes to allow the file to be parsed without immediate error but will fail at runtime.
    class Unite(models.Model): 
        LEVEL_CHOICES = [('', 'Choisir niveau'), ('paces', 'PACES'), ('2ème année', '2ème année'), ('3ème année', '3ème année'), ('4ème année', '4ème année'), ('5ème année', '5ème année'), ('6ème année', '6ème année'), ('Prépa IQ', 'Prépa IQ'), ('Autre', 'Autre'),]
        title = models.CharField(max_length=200)
        level = models.CharField(("Niveau"), max_length=50, choices=LEVEL_CHOICES, default="4ème année")
        class Meta: abstract = True
    class Chapter(models.Model): 
        unite = models.ForeignKey(Unite, on_delete=models.CASCADE, related_name='chapters', verbose_name="Unité d'Enseignement")
        title = models.CharField(max_length=200)
        class Meta: abstract = True

from .models import SharedItem # Import SharedItem from within the same app

# AJAX View to get Unites (Subjects) filtered by level
def ajax_get_unites(request):
    level_value = request.GET.get('level_value')
    unites_list = []
    if level_value:
        try:
            # Filter Unites based on the selected level value
            unites = Unite.objects.filter(level=level_value).order_by('title')
            unites_list = [{'id': unite.pk, 'text': unite.title} for unite in unites]
        except Unite.DoesNotExist:
            unites_list = []
        except Exception as e: # Catch potential errors during filtering
            print(f"Error fetching unites: {e}")
            unites_list = []
    
    return JsonResponse({'unites': unites_list})

# AJAX View to get Chapters filtered by Unite
def ajax_get_chapters(request):
    unite_id = request.GET.get('unite_id')
    chapters_list = []
    if unite_id:
        try:
            # Filter Chapters based on the selected Unite ID
            # Ensure 'unite' field in Chapter model is named correctly
            chapters = Chapter.objects.filter(unite=unite_id, is_active=True).order_by('order', 'title') 
            chapters_list = [{'id': chapter.pk, 'text': chapter.title} for chapter in chapters]
        except Chapter.DoesNotExist:
            chapters_list = []
        except Unite.DoesNotExist: # Handle case where unite_id is invalid
            chapters_list = []
        except Exception as e: # Catch potential errors during filtering
            print(f"Error fetching chapters: {e}")
            chapters_list = []
            
    return JsonResponse({'chapters': chapters_list})


@login_required
def upload_item_view(request):
    if request.method == 'POST':
        form = LessonExchangeForm(request.POST, request.FILES)
        
        if form.is_valid():
            with transaction.atomic():
                # Assign directly from cleaned_data
                level = form.cleaned_data.get('level') 
                unite = form.cleaned_data.get('unite') 
                chapter = form.cleaned_data.get('chapter')
                item_type = form.cleaned_data['item_type']
                uploaded_files = form.cleaned_data['files_and_images']

                for uploaded_file in uploaded_files:
                    SharedItem.objects.create(
                        uploaded_by=request.user,
                        item_type=item_type,
                        level=level,       # Assign the CharField value
                        unite=unite,       # Assign the FK object
                        chapter=chapter,   # Assign the FK object
                        shared_content=uploaded_file
                    )
            
            return redirect(reverse('echange:upload_success'))
    else:
        form = LessonExchangeForm()

    context = {
        'form': form,
        'allowed_file_extensions': SharedItem.ALLOWED_FILE_EXTENSIONS,
        'allowed_image_extensions': SharedItem.ALLOWED_IMAGE_EXTENSIONS,
        'max_size_mb': SharedItem.MAX_SIZE_MB,
        # Pass LEVEL_CHOICES to template for initial rendering if JS needs it
        # Ensure 'level' field in form uses these choices.
        'level_choices': Unite.LEVEL_CHOICES, 
    }
    return render(request, 'echange/upload_item.html', context)

# --- Keep existing success and view_items views ---
@login_required
def upload_success_view(request):
    context = {
        'recent_items': SharedItem.objects.filter(uploaded_by=request.user).order_by('-uploaded_at')[:5]
    }
    return render(request, 'echange/upload_success.html', context)

@login_required
def view_items_view(request):
    user_items = SharedItem.objects.filter(uploaded_by=request.user).order_by('-uploaded_at')
    
    context = {
        'shared_items': user_items,
    }
    return render(request, 'echange/view_items.html', context)


