import json
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from app_leao.services.deap_service import executar_otimizacao_faturas

def dashboard_view(request):
    """Renderiza a página principal do aplicativo."""
    return render(request, 'titulos.html')

@csrf_exempt # Nota: Em produção, utilize o token CSRF padrão do Django
def otimizar_api(request):
    """Endpoint REST para acionar a otimização."""
    if request.method == 'POST':
        data = json.loads(request.body)
        faturas = data.get('faturas', [])
        limite = float(data.get('limite', 0))

        resultado = executar_otimizacao_faturas(faturas, limite)
        return JsonResponse({'status': 'success', 'resultado': resultado})

    return JsonResponse({'status': 'error', 'message': 'Método não permitido'}, status=405)