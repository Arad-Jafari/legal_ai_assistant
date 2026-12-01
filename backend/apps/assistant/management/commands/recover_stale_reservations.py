from django.core.management.base import BaseCommand

from apps.assistant.services import recover_stale_reservations


class Command(BaseCommand):
    help = 'Release Tax Coin reservations for stale abandoned AI requests'

    def add_arguments(self, parser):
        parser.add_argument('--minutes', type=int, default=None)

    def handle(self, *args, **options):
        count = recover_stale_reservations(older_than_minutes=options['minutes'])
        self.stdout.write(self.style.SUCCESS(f'Released {count} stale reservation(s)'))
