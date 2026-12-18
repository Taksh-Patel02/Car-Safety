from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
import datetime
from .models import Area, RouteHistory
import requests
import os
import google.generativeai as genai

# Configure Google Gemini API
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

def get_weather():
    """Fetches current weather for Ahmedabad using OpenWeather API."""
    try:
        api_key = os.getenv("WEATHER_API_KEY")
        if not api_key:
            return "Clear"
            
        url = f"http://api.openweathermap.org/data/2.5/weather?q=Ahmedabad&appid={api_key}"
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        
        data = response.json()
        weather_main = data.get("weather", [{}])[0].get("main", "").lower()
        
        if "rain" in weather_main or "drizzle" in weather_main or "thunderstorm" in weather_main:
            return "Rainy"
        return "Clear"
    except Exception:
        return "Clear"

def get_traffic_level():
    """Calculates traffic level based on the current time of day."""
    current_hour = datetime.datetime.now().hour
    if (8 <= current_hour <= 11) or (17 <= current_hour <= 21):
        return "High"
    elif 12 <= current_hour <= 16:
        return "Moderate"
    else:
        return "Low"

def classify_road(route_name):
    """Classifies the road into Wide, Narrow, or Moderate based on keywords."""
    route_lower = route_name.lower()
    if "highway" in route_lower or "ring road" in route_lower:
        return "Wide"
    elif "society" in route_lower or "street" in route_lower:
        return "Narrow"
    else:
        return "Moderate"

def calculate_safety(route, traffic, weather, width):
    """Calculates an absolute safety score out of 100 based on heuristics."""
    score = 100
    
    if width == "Wide":
        score += 5
    elif width == "Narrow":
        score -= 20
        
    if traffic == "High":
        score -= 30
    elif traffic == "Moderate":
        score -= 10
        
    if weather == "Rainy":
        score -= 25
        
    # Boundary limiting
    if score > 100:
        return 100
    elif score < 0:
        return 0
    return score

def analyze_routes(source, destination, traffic, weather, vehicle):
    """Generates strictly evaluated routes through a unified Gemini processing pass."""
    prompt = f"""
Given source {source}, destination {destination}, traffic {traffic}, weather {weather}, vehicle {vehicle}, suggest 2 routes and pick safest one.

Format the output EXACTLY as follows:
Route 1: [First Route Name]
Route 2: [Second Route Name]
Best: [Safest Route Name]
Explanation: [2-3 short lines explaining why]
"""
    try:
        print("--- Gemini Unified Routing Prompt ---")
        print(prompt)
        
        models = [
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-flash-latest",
            "gemini-pro-latest"
        ]
        
        for model_name in models:
            try:
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(prompt)
                
                if response and hasattr(response, 'text') and response.text:
                    print(f"--- Gemini Unified Raw Response [{model_name}] ---")
                    print(response.text)
                    
                    text = response.text.strip()
                    
                    # Robust structured extraction handling
                    route1 = text.split("Route 1:")[1].split("Route 2:")[0].strip() if "Route 1:" in text else "Standard Route"
                    route2 = text.split("Route 2:")[1].split("Best:")[0].strip() if "Route 2:" in text else "Alternative Route"
                    best = text.split("Best:")[1].split("Explanation:")[0].strip() if "Best:" in text else route1
                    explanation_raw = text.split("Explanation:")[1].strip() if "Explanation:" in text else text
                    
                    explanation = "\n".join(explanation_raw.split("\n")[:3])
                    
                    return [route1, route2], best, explanation
                    
            except Exception as e:
                print(f"Model {model_name} failed:", str(e))
                continue
                
        # If all loops exhaust with failures
        return ["Standard Highway", "City Ring"], "Standard Highway", "Fallback safely assigned due to an error fetching analytics."
        
    except Exception as e:
        print("Gemini Global Error:", str(e))
        return ["Standard Highway", "City Ring"], "Standard Highway", "Fallback safely assigned due to an error fetching analytics."

@login_required
def home(request):
    areas = Area.objects.all()
    context = {
        'areas': areas,
    }
    if request.method == 'POST':
        print("POST received")
        source_id = request.POST.get("source")
        destination_id = request.POST.get("destination")
        vehicle = request.POST.get("vehicle", "car")

        if source_id and destination_id and source_id == destination_id:
            context['error'] = "Source and destination cannot be the same"
            return render(request, 'home.html', context)
            
        # Get area names from IDs
        source_obj = Area.objects.filter(id=source_id).first()
        dest_obj = Area.objects.filter(id=destination_id).first()
        source = source_obj.name if source_obj else str(source_id)
        destination = dest_obj.name if dest_obj else str(destination_id)

        print(f"Source: {source}, Destination: {destination}")

        # Integrate AI Flow unified operation
        weather = get_weather()
        traffic = get_traffic_level()
        
        print("Before Gemini call")
        routes, best_route, explanation = analyze_routes(source, destination, traffic, weather, vehicle)
        print("After Gemini call")

        # Distinguish alternatives distinct variables
        route1 = routes[0] if routes else "Standard Route"
        route2 = routes[1] if len(routes) > 1 else "Alternative Route"
        
        # Calculate isolated algorithmic safety scores securely
        w1 = classify_road(route1)
        w2 = classify_road(route2)
        score1 = calculate_safety(route1, traffic, weather, w1)
        score2 = calculate_safety(route2, traffic, weather, w2)
        
        alternative_route = route2 if best_route != route2 else route1

        context.update({
            'source': source,
            'destination': destination,
            'best_route': best_route,
            'alternative_route': alternative_route,
            'route1': route1,
            'route2': route2,
            'route1_score': score1,
            'route2_score': score2,
            'traffic': traffic,
            'weather': weather,
            'explanation': explanation,
        })
        
        print("Before returning response")
        if request.user.is_authenticated:
            RouteHistory.objects.create(
                user=request.user,
                source=source,
                destination=destination,
                best_route=best_route,
                safety_score=score1 if best_route == route1 else score2
            )

        if 'areas' in context:
            del context['areas']
        request.session["result_data"] = context
        return redirect("result")
            
    return render(request, 'home.html', context)

def register_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        if User.objects.filter(username=username).exists():
            return render(request, "register.html", {"error": "User already exists"})

        User.objects.create_user(username=username, password=password)
        return redirect("login")

    return render(request, "register.html")

def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect("home")
        else:
            return render(request, "login.html", {"error": "Invalid credentials"})

    return render(request, "login.html")

def logout_view(request):
    logout(request)
    return redirect("login")

@login_required
def dashboard_view(request):
    return render(request, "dashboard.html")

@login_required
def result_view(request):
    context = request.session.get("result_data")

    if not context:
        return redirect("home")

    return render(request, "result.html", context)

@login_required
def history_view(request):
    history = RouteHistory.objects.filter(user=request.user).order_by('-created_at')
    return render(request, "history.html", {"history": history})

def landing_view(request):
    return render(request, "landing.html")
