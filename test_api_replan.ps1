$API = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"

Write-Output "`n=== TEST 6: POST /replan - late_arrival ==="
$body = @{
    change_type = "late_arrival"
    arrival_time = "18:00"
} | ConvertTo-Json -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 40

Write-Output "`n=== TEST 7: POST /replan - extra_guests ==="
$body = @{
    change_type = "extra_guests"
    new_guests = @(
        @{
            name = "Test Guest"
            family = "TestFamily"
            needs_room = "yes"
            needs_vehicle = "yes"
            side = "bride"
            elder = $false
            wheelchair = $false
            relative = $false
            wishes = @()
        }
    )
} | ConvertTo-Json -Depth 5 -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 40

Write-Output "`n=== TEST 8: POST /replan - cancelled_guest ==="
$body = @{
    change_type = "cancelled_guest"
    guest_ids = @("g1")
} | ConvertTo-Json -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 40

Write-Output "`n=== TEST 9: POST /replan - room_unavailable (with locked guest) ==="
$body = @{
    change_type = "room_unavailable"
    room_number = "202"
    reason = "Plumbing issue"
} | ConvertTo-Json -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 50

Write-Output "`n=== TEST 10: POST /replan - vehicle_breakdown ==="
$body = @{
    change_type = "vehicle_breakdown"
    vehicle_name = "Car B"
    available_from = "16:00"
} | ConvertTo-Json -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 40

Write-Output "`n=== TEST 11: POST /replan - event_time_change ==="
$body = @{
    change_type = "event_time_change"
    event_name = "Sangeet"
    new_start = "21:00"
    new_place = "Grand Ballroom"
    travel_minutes = 35
} | ConvertTo-Json -Compress
$response = curl.exe -s -X POST -H "Content-Type: application/json" -d "$body" "$API/replan"
$response | python -m json.tool | Select-Object -First 40

Write-Output "`n=== All replan API tests completed ==="
