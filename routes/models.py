from django.db import models
from django.contrib.auth.models import User

class Area(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

class RouteHistory(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    source = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    best_route = models.CharField(max_length=255)
    safety_score = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
