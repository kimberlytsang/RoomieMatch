"""Business rules and database queries for roommate discovery."""

from io import BytesIO
import warnings

from PIL import Image

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import Role

from .models import (
    BudgetRange,
    Location,
    PartyPreference,
    PetsPreference,
    Preference,
    Profile,
    SleepPreference,
)
from .matching import compatibility_percentage


def list_available_roommates(
    viewer,
    *,
    location_id=None,
    budget_range=None,
    pets_preference=None,
    sleep_preference=None,
    party_preference=None,
    name="",
):
    """Return profiles a signed-in seeker can browse.

    A seeker never appears in their own results, and profiles without the
    preference information shown on a roommate card are not browseable yet.
    """
    roommates = (
        Profile.objects.select_related("user__preference__location")
        .filter(user__preference__isnull=False)
        .filter(show_in_roommate_search=True)
        .exclude(user=viewer)
    )
    if location_id is not None:
        roommates = roommates.filter(user__preference__location_id=location_id)
    if budget_range in BudgetRange.values:
        roommates = roommates.filter(user__preference__budget_range=budget_range)
    if pets_preference in PetsPreference.values:
        roommates = roommates.filter(user__preference__pets_preference=pets_preference)
    if sleep_preference in SleepPreference.values:
        roommates = roommates.filter(user__preference__sleep_preference=sleep_preference)
    if party_preference in PartyPreference.values:
        roommates = roommates.filter(user__preference__party_preference=party_preference)
    if name.strip():
        roommates = roommates.filter(display_name__icontains=name.strip())
    return roommates.order_by("display_name")


def get_available_roommate(viewer, user_id):
    """Return one browseable roommate, or raise Profile.DoesNotExist.

    Keeping this lookup here ensures a URL cannot expose the signed-in
    seeker's own profile or a profile that is no longer available.
    """
    return list_available_roommates(viewer).get(user_id=user_id)


class IncompleteRoommateProfile(Exception):
    pass


def _has_complete_matching_data(profile, preference):
    return bool(
        profile.display_name.strip()
        and preference.location_id
        and preference.budget_range in BudgetRange.values
        and preference.pets_preference in PetsPreference.values
        and preference.sleep_preference in SleepPreference.values
        and preference.party_preference in PartyPreference.values
    )


def get_suggested_roommates(viewer, *, limit=5):
    """Return up to ``limit`` eligible profiles with their compatibility scores.

    The viewer must have a complete profile and preference record. Ineligible
    candidate records are skipped; the boolean result flags an all-unscorable
    candidate set so the UI can avoid presenting misleading percentages.
    """
    viewer_profile = Profile.objects.filter(user=viewer).first()
    viewer_preference = (
        Preference.objects.select_related("location").filter(user=viewer).first()
    )
    if (
        viewer_profile is None
        or viewer_preference is None
        or not _has_complete_matching_data(viewer_profile, viewer_preference)
    ):
        raise IncompleteRoommateProfile

    candidates = (
        Profile.objects.select_related("user__preference__location")
        .filter(user__role=Role.SEEKER, user__preference__isnull=False)
        .filter(show_in_roommate_search=True)
        .exclude(user=viewer)
    )
    recommendations = []
    complete_candidate_count = 0
    comparable_candidate_count = 0
    for profile in candidates:
        preference = profile.user.preference
        if not _has_complete_matching_data(profile, preference):
            continue
        complete_candidate_count += 1
        score = compatibility_percentage(viewer_preference, preference)
        if score is not None:
            comparable_candidate_count += 1
        if score is not None and score > 0:
            profile.compatibility_percentage = score
            recommendations.append(profile)

    recommendations.sort(
        key=lambda profile: (
            -profile.compatibility_percentage,
            profile.display_name.casefold(),
            str(profile.user_id),
        )
    )
    no_comparable_preferences = (
        complete_candidate_count > 0 and comparable_candidate_count == 0
    )
    return (
        recommendations[:limit],
        no_comparable_preferences,
        complete_candidate_count > 0,
    )


class ProfileAlreadyExists(Exception):
    pass


def _clean_profile_picture(upload):
    """Return verified JPEG/PNG bytes, or None when no file was selected."""
    if upload is None:
        return None
    limit = 2 * 1024 * 1024
    if upload.size > limit:
        raise ValidationError({"profile_picture": "Profile photo must be 2 MB or smaller."})
    data = upload.read(limit + 1)
    if len(data) > limit:
        raise ValidationError({"profile_picture": "Profile photo must be 2 MB or smaller."})
    if not data:
        raise ValidationError({"profile_picture": "Choose a non-empty image file."})

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as picture:
                image_format = picture.format
                picture.verify()
            # Reopen to decode the pixels too; verify alone misses truncated JPEGs.
            with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as picture:
                picture.load()
        extensions, content_type = {
            "JPEG": ({"jpg", "jpeg"}, "image/jpeg"),
            "PNG": ({"png"}, "image/png"),
        }[image_format]
        if (upload.name.rsplit(".", 1)[-1].lower() not in extensions
                or upload.content_type != content_type):
            raise ValueError("Image format does not match its filename or type.")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise ValidationError({"profile_picture": "Choose a valid JPEG or PNG image."})
    return data


def create_profile(
    user, *, display_name, bio, location_id, budget_range, pets_preference,
    profile_picture=None, sleep_preference=None, party_preference=None,
):
    """US-15: validate and create a profile and its preferences together."""
    display_name = display_name.strip()
    bio = bio.strip()
    errors = {}
    if not display_name:
        errors["display_name"] = "Enter your name."
    elif "\x00" in display_name:
        errors["display_name"] = "Name cannot contain null characters."
    elif len(display_name) > 50:
        errors["display_name"] = "Name must be at most 50 characters."
    if "\x00" in bio:
        errors["bio"] = "About me cannot contain null characters."
    elif len(bio) > 500:
        errors["bio"] = "About me must be at most 500 characters."
    preferences = {
        "location_id": location_id, "budget_range": budget_range,
        "pets_preference": pets_preference,
    }
    if sleep_preference is not None:
        preferences["sleep_preference"] = sleep_preference
    if party_preference is not None:
        preferences["party_preference"] = party_preference
    try:
        preferences = _clean_preferences(preferences)
    except ValidationError as exc:
        errors.update(exc.message_dict)
    if errors:
        raise ValidationError(errors)

    picture = _clean_profile_picture(profile_picture)

    with transaction.atomic():
        # Lock the owner so repeated submissions cannot create two profiles.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        if Profile.objects.filter(user=user).exists():
            raise ProfileAlreadyExists
        Preference.objects.update_or_create(
            user=user,
            defaults=preferences,
        )
        return Profile.objects.create(
            user=user,
            display_name=display_name,
            bio=bio,
            profile_picture=picture,
            show_in_roommate_search=True,
        )


def _clean_profile_text(values):
    """Validate the supplied name and bio fields for updates."""
    cleaned = {}
    errors = {}

    for field, label, max_length in (
        ("display_name", "Name", 50),
        ("bio", "About me", 500),
    ):
        if field not in values:
            continue

        value = values[field]
        if not isinstance(value, str):
            errors[field] = f"{label} must be text."
            continue

        value = value.strip()
        if field == "display_name" and not value:
            errors[field] = "Enter your name."
        elif "\x00" in value:
            errors[field] = f"{label} cannot contain null characters."
        elif len(value) > max_length:
            errors[field] = f"{label} must be at most {max_length} characters."
        else:
            cleaned[field] = value

    if errors:
        raise ValidationError(errors)

    return cleaned


def get_profile(user):
    """Get the current user's profile."""
    return Profile.objects.get(user=user)


def update_profile(user, changes, *, profile_picture=None, remove_picture=False):
    """Update profile text and upload or remove a photo together."""
    if not isinstance(changes, dict):
        raise ValidationError("Profile changes must be an object.")

    allowed_fields = {"display_name", "bio"}
    if set(changes) - allowed_fields:
        raise ValidationError("Only name and about me can be updated.")
    if not changes:
        raise ValidationError("Provide a name or about me to update.")

    cleaned = _clean_profile_text(changes)
    if remove_picture and profile_picture is not None:
        raise ValidationError({"profile_picture": "Choose a new photo or Remove Photo, not both."})
    picture = _clean_profile_picture(profile_picture)
    if remove_picture:
        cleaned["profile_picture"] = None
    elif picture is not None:
        cleaned["profile_picture"] = picture

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        profile = get_profile(user)

        for field, value in cleaned.items():
            setattr(profile, field, value)

        if user.is_admin:
            cleaned["show_in_roommate_search"] = True
            profile.show_in_roommate_search = True

        profile.save(update_fields=list(cleaned))
        return profile


def delete_profile(user):
    """Delete the profile while keeping the account and preferences."""
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        profile = get_profile(user)
        profile.delete()


def _clean_preferences(values):
    """Validate shared preference fields, preserving omitted lifestyle choices."""
    errors = {}
    location_id = values.get("location_id", "")
    if isinstance(location_id, bool) or not isinstance(location_id, (int, str)):
        location_id = 0
    try:
        location_id = int(location_id)
    except (TypeError, ValueError):
        location_id = 0
    location = (
        Location.objects.filter(pk=location_id).first()
        if 0 < location_id <= 2147483647 else None
    )
    if location is None:
        errors["location_id"] = "Choose a valid location."
    cleaned = {"location": location}
    for field, choices, message in (
        ("budget_range", BudgetRange, "Choose a valid monthly budget."),
        ("pets_preference", PetsPreference, "Choose a pet preference."),
        ("sleep_preference", SleepPreference, "Choose a valid sleep preference."),
        ("party_preference", PartyPreference, "Choose a valid party preference."),
    ):
        if field in ("sleep_preference", "party_preference") and field not in values:
            continue
        value = values.get(field, "")
        if value not in choices.values:
            errors[field] = message
        else:
            cleaned[field] = value
    if errors:
        raise ValidationError(errors)
    return cleaned


def get_preferences(user):
    return Preference.objects.select_related("location").get(user=user)


def save_preferences(user, values):
    """Create or replace the current user's preferences without changing their profile."""
    fields = {"location_id", "budget_range", "pets_preference", "sleep_preference", "party_preference"}
    if not isinstance(values, dict) or set(values) - fields:
        raise ValidationError("Only location, budget, pet, sleep and party preferences can be saved.")
    cleaned = _clean_preferences(values)
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        preference, _ = Preference.objects.update_or_create(user=user, defaults=cleaned)
        return preference


def search_locations(query):
    query = query.strip()
    if len(query) > 100 or "\x00" in query:
        raise ValidationError("Enter a valid location name of at most 100 characters.")
    if not query:
        return Location.objects.none()
    return Location.objects.filter(city__icontains=query).order_by("city", "state")[:20]
