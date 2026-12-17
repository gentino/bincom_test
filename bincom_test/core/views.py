from django.db import transaction
from django.db.models import Max, Sum
from django.shortcuts import render
from django.utils import timezone
from .models import Lga, Ward, PollingUnit, PuResult, Party

def dropdowns():
    return {
        'lgas': Lga.objects.filter(state_id=25).order_by('lga_name'),
        'wards': list(Ward.objects.order_by('ward_name')
                      .values('ward_id', 'ward_name', 'lga_id')),
        'units': list(PollingUnit.objects.order_by('polling_unit_name')
                      .values('uniqueid', 'polling_unit_name', 'ward_id', 'lga_id')),
    }

def totals(unit_ids):
    return (PuResult.objects.filter(polling_unit_uniqueid__in=unit_ids)
            .values('party_abbreviation')
            .annotate(total=Sum('party_score'))
            .order_by('-total'))

def polling_unit(request):
    context = dropdowns()
    unit = request.GET.get('unit', '')
    if unit.isdigit():
        context['chosen'] = PollingUnit.objects.filter(uniqueid=unit).first()
        context['results'] = totals([unit])
    return render(request, 'core/polling_unit.html', context)

def lga_result(request):
    context = dropdowns()
    lga = request.GET.get('lga', '')
    if lga.isdigit():
        ids = PollingUnit.objects.filter(lga_id=lga).values_list('uniqueid', flat=True)
        context['chosen'] = Lga.objects.filter(lga_id=lga, state_id=25).first()
        context['results'] = totals([str(i) for i in ids])
    return render(request, 'core/lga_result.html', context)

def new_result(request):
    context = dropdowns()
    # parties = [p.partyid[:4] for p in Party.objects.all()]
    parties = [p.partyid for p in Party.objects.all()]
    context['parties'] = parties

    if request.method == 'POST':
        data = request.POST
        name = data.get('name', '').strip()
        number = data.get('number', '').strip()
        user = data.get('user', '').strip()
        scores = {p: data.get('score_' + p, '') for p in parties}
        ward = None
        
        if data.get('lga', '').isdigit() and data.get('ward', '').isdigit():
            ward = Ward.objects.filter(lga_id=data['lga'], ward_id=data['ward']).first()

        if not (ward and name and number and user and all(s.isdecimal() for s in scores.values())):
            context['error'] = 'Fill every field. Scores must be 0 or more.'
            
        elif PollingUnit.objects.filter(polling_unit_number=number).exists():
            context['error'] = 'That polling unit number already exists.'
            
        else:
            with transaction.atomic():
                last = PollingUnit.objects.filter(
                    lga_id=ward.lga_id, ward_id=ward.ward_id
                ).aggregate(m=Max('polling_unit_id'))['m'] or 0
                unit = PollingUnit.objects.create(polling_unit_id=last + 1, ward_id=ward.ward_id,
                    lga_id=ward.lga_id, uniquewardid=ward.uniqueid,
                    polling_unit_number=number, polling_unit_name=name)
                for party, score in scores.items():
                    PuResult.objects.create(
                        polling_unit_uniqueid=str(unit.uniqueid),
                        party_abbreviation=party, party_score=int(score),
                        entered_by_user=user, date_entered=timezone.now(),
                        user_ip_address=request.META.get('REMOTE_ADDR', ''))
                    
            context = dropdowns() 
            context['parties']= parties
            context['success'] =f'Saved {name}.'

    return render(request, 'core/new_result.html', context)